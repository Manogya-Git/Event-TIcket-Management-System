import base64
from datetime import date, timezone
import json

from rest_framework.exceptions import ValidationError
import requests

from rest_framework.decorators import action
from django.shortcuts import get_object_or_404
from rest_framework import generics, status, viewsets
from rest_framework.permissions import AllowAny, BasePermission, SAFE_METHODS
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import (
    Artist,
    PromoCode,
    Ticket,
    Event,
    Category,
    Booking,
    Venue,
    VenueBookingInquiry,
    ArtistBookingInquiry,
    ContactMessage,
)
from .serializer import (
    ArtistSerializer,
    PromoCodeSerializer,
    TicketSerializer,
    EventSerializer,
    CategorySerializer,
    BookingSerializer,
    EsewaPaymentInitSerializer,
    KhaltiPaymentInitSerializer,
    VenueSerializer,
    VerifyKhaltiPaymentSerializer,
    VenueBookingInquirySerializer,
    ArtistBookingInquirySerializer,
    ContactMessageSerializer,
    
 
)
from .utils import (

    generate_esewa_signature,
    send_booking_confirmation_email,
    validate_promocode,
    verify_esewa_signature,
)
import uuid
from django.conf import settings


class IsStaffOrReadOnly(BasePermission):
    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or bool(
            request.user and request.user.is_staff
        )



class TicketViewSet(viewsets.ModelViewSet):
    def get_queryset(self):
        queryset = Ticket.objects.all()
        event_slug = self.request.query_params.get('event')
        if event_slug:
            queryset = queryset.filter(event__slug=event_slug)
        return queryset
    serializer_class = TicketSerializer

class EventViewSet(viewsets.ModelViewSet):
    queryset = Event.objects.all()
    serializer_class = EventSerializer
    lookup_field = 'slug'

class CategoryViewSet(viewsets.ModelViewSet):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = [IsStaffOrReadOnly]

class BookingViewSet(viewsets.ModelViewSet):
    def get_queryset(self):
        queryset = Booking.objects.select_related("ticket__event").order_by(
            "-created", "-id"
        )
        status = self.request.query_params.get('status')
        event = self.request.query_params.get('event')
        if status:
            queryset = queryset.filter(status=status)
        if event:
            queryset = queryset.filter(ticket__event=event)
        return queryset

    serializer_class = BookingSerializer

    @action(detail=False,methods=['get']) 
    def retrieve_by_transaction(self,request):
        transaction_uuid = request.query_params.get("transaction_uuid")
        if not transaction_uuid:
            return Response(
                            {"detail": "this uuid is not available "},
                            status=400,
                        )
        booking = get_object_or_404(
                    Booking,
                    transaction_uuid=transaction_uuid
                )
        serializer = self.serializer_class(booking)
        return Response(serializer.data)
        



class InitiatEsewaPaymentView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = EsewaPaymentInitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        booking = get_object_or_404(
            Booking, pk=serializer.validated_data["booking_id"]
        )

        if booking.status != "PENDING":
            return Response(
                {"detail": "this booking is not eligible for payment"},
                status=400,
            )

        amount = f"{booking.total_price():.2f}"
        tax_amount = "0.00"
        service_charge = "0.00"
        delivery_charge = "0.00"
        total_amount = f"{float(amount) + float(tax_amount) + float(service_charge) + float(delivery_charge):.2f}"
        transaction_uuid = f"{booking.id}-{uuid.uuid4().hex}"
        booking.transaction_uuid = transaction_uuid
        booking.save(update_fields=["transaction_uuid"])

        signature = generate_esewa_signature(
            total_amount=total_amount,
            transaction_uuid=transaction_uuid,
            product_code=settings.ESEWA_PRODUCT_CODE,
        )

        payload = {
            "amount": amount,
            "tax_amount": tax_amount,
            "total_amount": total_amount,
            "transaction_uuid": transaction_uuid,
            "product_code": settings.ESEWA_PRODUCT_CODE,
            "product_service_charge": service_charge,
            "product_delivery_charge": delivery_charge,
            "success_url": settings.ESEWA_SUCCESS_URL,
            "failure_url": settings.ESEWA_FAILURE_URL,
            "signed_field_names": "total_amount,transaction_uuid,product_code",
            "signature": signature,
        }
        return Response(
            {
                "form_url": settings.ESEWA_FORM_URL,
                "payload": payload,
            }
        )
        

class VerifyEsewaPaymentView(APIView):
    def post(self,request):
        encoded_data = request.data.get("data")
        if not encoded_data:
            return Response({"error":"Missing data"},status=400)

        decoded_bytes = base64.b64decode(encoded_data)
        decoded_json = json.loads(decoded_bytes)
        is_valid = verify_esewa_signature(decoded_json)
        if not is_valid:

            return Response({"error":"Invalid Signature"},status = 400)
        if decoded_json["status"] != "COMPLETE":
            return Response({"error":"Payment not completed"},status=400)
        transaction_uuid = decoded_json["transaction_uuid"]
        booking = get_object_or_404(
            Booking,
            transaction_uuid=transaction_uuid
        )

        confirmed = Booking.objects.filter(
            pk=booking.pk,
            status="PENDING",
        ).update(status="CONFIRMED")
        if confirmed:
            send_booking_confirmation_email(booking)
        booking.status = "CONFIRMED"

        return Response({
            "message": "Payment verified successfully",
            "booking_id": booking.id,
            "status": booking.status,
        })

class InitiateKhaltiPaymentView(APIView):
    def post(self,request):
        serializer = KhaltiPaymentInitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        booking = get_object_or_404(Booking,pk=serializer.validated_data["booking_id"])

        if booking.status != "PENDING":
            return Response({"error":"this booking id is not available"},status=400)

        first_item = booking.items.first()
        purchase_order_id = f"{booking.id}-{uuid.uuid4().hex}"
        amount = booking.total_price() * 100
        purchase_order_name = f"{first_item.ticket.event.title} -{first_item.ticket.ticket_type} "
        customer_info = {
            "name":booking.full_name,
            "email":booking.email,
            "phone":booking.phone_number

        }
        payload_dict ={
            "return_url":settings.KHALTI_SUCCESS_URL,
            "website_url": settings.FRONTEND_URL,
            "amount":amount,
            "purchase_order_id":purchase_order_id,
            "purchase_order_name":purchase_order_name,
            "customer_info": customer_info

        }

        response = requests.post(
            settings.KHALTI_INITIATE_URL,
            json=payload_dict,
            headers={
                "Authorization": f"Key {settings.KHALTI_SECRET_KEY}",
                "Content-Type": "application/json",

            },
        )
        if response.status_code != 200:
            return Response({
                "error":"Failed to initiate Khalti payment"
            },status=400)

        khalti_data = response.json()

        pidx = khalti_data["pidx"]
        payment_url = khalti_data["payment_url"]
        booking.payment_method = "KHALTI"
        booking.khalti_pidx = pidx
        booking.save(update_fields=["khalti_pidx","payment_method"])
        return Response({
            "payment_url":payment_url
        })
        
class VerifyKhaltiPaymentView(APIView):
    def post(self, request):
        serializer = VerifyKhaltiPaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        pidx = serializer.validated_data["pidx"]

        response = requests.post(
            settings.KHALTI_LOOKUP_URL,
            json={"pidx": pidx},
            headers={
                "Authorization": f"Key {settings.KHALTI_SECRET_KEY}",
                "Content-Type": "application/json",
            },
        )
        if response.status_code != 200:
            return Response({
                "error":"ailed to verify Khalti payment"
            },status =400)
        lookup_data = response.json()
        if lookup_data["status"] != "Completed":
            return Response({
                "error":"Payment not completed "
            },status=400)

        booking = get_object_or_404(Booking,khalti_pidx=pidx)
        confirmed = Booking.objects.filter(
            pk=booking.pk,
            status="PENDING",
        ).update(status="CONFIRMED")
        if confirmed:
            send_booking_confirmation_email(booking)
        booking.status = "CONFIRMED"
        return Response({
               "message": "Payment verified successfully",
                        "booking_id": booking.id,
                        "status": booking.status,
        })

class VenueBookingInquiryCreateView(
    generics.GenericAPIView,
    generics.mixins.ListModelMixin,
    generics.mixins.CreateModelMixin,
    generics.mixins.DestroyModelMixin,
):
    queryset = VenueBookingInquiry.objects.all().order_by("-id")
    serializer_class = VenueBookingInquirySerializer
    permission_classes = [AllowAny]

    def get(self, request, *args, **kwargs):
        if kwargs.get("pk") is not None:
            return self.retrieve(request, *args, **kwargs)
        return self.list(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        return self.create(request, *args, **kwargs)

    def delete(self, request, *args, **kwargs):
        return self.destroy(request, *args, **kwargs)


class ArtistBookingInquiryCreateView(
    generics.GenericAPIView,
    generics.mixins.ListModelMixin,
    generics.mixins.CreateModelMixin,
    generics.mixins.DestroyModelMixin,
):
    queryset = ArtistBookingInquiry.objects.all().order_by("-id")
    serializer_class = ArtistBookingInquirySerializer
    permission_classes = [AllowAny]

    def get(self, request, *args, **kwargs):
        if kwargs.get("pk") is not None:
            return self.retrieve(request, *args, **kwargs)
        return self.list(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        return self.create(request, *args, **kwargs)

    def delete(self, request, *args, **kwargs):
        return self.destroy(request, *args, **kwargs)


class ContactMessageCreateView(generics.CreateAPIView):
    serializer_class = ContactMessageSerializer
    permission_classes = [AllowAny]


class VenueViewSet(viewsets.ModelViewSet):
    queryset = Venue.objects.all()
    serializer_class = VenueSerializer
    permission_classes = [IsStaffOrReadOnly]
    lookup_field = 'slug'

class ArtistViewSet(viewsets.ModelViewSet):
    queryset = Artist.objects.all()
    serializer_class = ArtistSerializer
    permission_classes = [IsStaffOrReadOnly]
    lookup_field = 'slug'

class PromoCodeValidateAPIView(APIView):
    permission_classes = [AllowAny] 
    def post(self, request):
        code = request.data.get("code")
        if not code:
            return Response({"error": "Promo code is required"}, status=400)

        code = code.upper()
        promo_code = get_object_or_404(PromoCode, code=code)
        active = promo_code.active
        event_id = request.data.get("event_id")

        try:
            validate_promocode(promo_code=promo_code,event_id=event_id)
        except ValidationError as e :
            return Response({"error": str(e)}, status=400)

        items = request.data.get("items")
        subtotal = 0
        for item in items:
            ticket_id = item["ticket"]
            quantity = item["quantity"]
            ticket = get_object_or_404(Ticket, id=ticket_id)
            subtotal += ticket.price * quantity

        discount_amount = (subtotal * promo_code.discount) / 100
        new_total = subtotal - discount_amount

        return Response({
            "valid": True,
            "discount_amount": discount_amount,
            "new_total": new_total,
            "message": f"{promo_code.discount}% discount applied!"
        }, status=200)

class PromoCodeAdminAPIView(APIView):
    permission_classes = [IsStaffOrReadOnly] 
    def get_object(self, pk):
        return get_object_or_404(PromoCode, pk=pk)
    
    def get(self, request, pk=None):
        if pk is not None:
            promo = self.get_object(pk)
            return Response(PromoCodeSerializer(promo).data)

        promo_codes = PromoCode.objects.all()
        serializer = PromoCodeSerializer(promo_codes, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def post(self, request):
        serializer = PromoCodeSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data, status=status.HTTP_201_CREATED)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)



    def patch(self,request,pk):
        promo = self.get_object(pk)
        serializer = PromoCodeSerializer(promo, data=request.data)
        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data,status=status.HTTP_200_OK)
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

    def delete(self,request,pk):
        promo = self.get_object(pk)
        promo.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)







            

            




        
        

        

 
 



        




