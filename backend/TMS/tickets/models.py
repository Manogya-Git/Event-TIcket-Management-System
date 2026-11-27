from django.db import models
from django.conf import settings
from django.utils.text import slugify
from django.core.validators import MinValueValidator,MaxValueValidator

# Create your models here.



class Category(models.Model):
    name = models.CharField(max_length=20)

    def __str__(self):
        return self.name

class Event(models.Model):
    STATUS_CHOICES = [
        ("DRAFT", "Draft"),
        ("CANCELLED", "Cancelled"),
        ("PUBLISHED", "Published"),
        ("COMPLETED", "Completed"),
    ]
        
    title = models.CharField(max_length=100)
    slug = models.SlugField(max_length=150, unique=True,blank=True, null=True)
    description = models.TextField()
    category = models.ForeignKey(Category, on_delete=models.SET_NULL,null=True,blank=True, related_name='events')
    organizer = models.CharField(max_length=100)
    venue = models.CharField(max_length=100)
    start_date = models.DateField()
    end_date = models.DateField()
    image = models.ImageField(upload_to='uploads/events/',blank=True, null=True)
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="DRAFT"
    )
    created_at = models.DateField(auto_now_add=True)
    updated_at = models.DateField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
            condition=models.Q(end_date__gte=models.F("start_date")),
            name="end_date_after_start_date",
        )
        ]
    def __str__(self):
        return self.title

    def save(self,*args,**kwargs):
        if not self.slug:
            base_slug = slugify(self.title)
            slug = base_slug
            counter = 1
            while Event.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter +=1
            self.slug = slug
        super().save(*args, **kwargs)


class Ticket(models.Model):
    TICKET_CHOICES = [
        ("REGULAR", "Regular"),
        ("VIP", "VIP"),
        ("VVIP", "VVIP"),
    ]
    event = models.ForeignKey(Event,on_delete=models.CASCADE,related_name='tickets')
    ticket_type = models.CharField(choices=TICKET_CHOICES,default="REGULAR",max_length=10)
    quantity = models.PositiveIntegerField(default=0)
    sold_quantity = models.PositiveIntegerField(default=0)
    price = models.IntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
            fields = ['event','ticket_type'],
            name = 'unique_ticket_type_per_event'
            )
        ]

    def __str__(self):
        return f"{self.event.title} - {self.ticket_type}"

class PromoCode(models.Model):
    code = models.CharField(max_length=50,unique=True)
    valid_from = models.DateField()
    valid_to = models.DateField()
    discount = models.IntegerField(validators=[MinValueValidator(0)],help_text='Percentage value (0 to 100)')
    active = models.BooleanField()
    applicable_events = models.ManyToManyField(Event,blank=True)

    def __str__(self):
        return self.code


class Booking(models.Model):
    STATUS_CHOICE = [
        ("PENDING", "Pending"),
        ("CONFIRMED", "Confirmed"),
        ("CANCELLED", "Cancelled"),
    ]
    PAYMENT_CHOICE = [
        ("ESEWA","Esewa"),
         ("KHALTI","Khalti"),
    ]
    ticket = models.ForeignKey(Ticket,on_delete=models.CASCADE,related_name='bookings',null=True, blank=True)
    quantity = models.PositiveIntegerField(default=1,null=True, blank=True)
    status = models.CharField(max_length=20,choices=STATUS_CHOICE, default='PENDING')
    created = models.DateTimeField(auto_now_add=True)
    full_name = models.CharField(max_length=100)
    email = models.EmailField()
    phone_number = models.CharField(max_length=20)
    address = models.CharField(max_length=255, blank=True)
    transaction_uuid = models.CharField(max_length=100,blank=True,null=True)
    payment_method = models.CharField(max_length=20,choices=PAYMENT_CHOICE)
    khalti_pidx = models.CharField(max_length = 100,blank=True,null=True)
    promocode = models.ForeignKey(PromoCode,on_delete=models.PROTECT,null=True)
    discount_amount = models.IntegerField(null=True)
    


    def total_price(self):
        subtotal = sum(item.unit_price * item.quantity for item in self.items.all())
        discount = self.discount_amount or 0 
        return subtotal - discount

    def __str__(self):
        return f"- {self.ticket} - {self.quantity}"

class BookingItem(models.Model):
    booking = models.ForeignKey(Booking,on_delete=models.CASCADE,related_name="items")
    ticket = models.ForeignKey(Ticket,on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.IntegerField()
    

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["booking","ticket"],
                name="unique_ticket_per_booking",
            )
        ]


class Venue(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=150, unique=True,blank=True, null=True)
    address = models.CharField(max_length=255, blank=True)
    image = models.ImageField(upload_to='uploads/venue/',blank=True, null=True)
    capacity = models.PositiveIntegerField(default=0)
    description = models.TextField(null=True)

    def save(self,*args,**kwargs):
        if not self.slug:
            base_slug = slugify(self.name)
            slug = base_slug
            counter = 1
            while Venue.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter +=1
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return f"- {self.name} "

class Artist(models.Model):
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=150, unique=True,blank=True, null=True)
    image = models.ImageField(upload_to='uploads/artist/',blank=True, null=True)
    description = models.TextField(null=True)
    def save(self,*args,**kwargs):
        if not self.slug:
            base_slug = slugify(self.name)
            slug = base_slug
            counter = 1
            while Artist.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f"{base_slug}-{counter}"
                counter +=1
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return f"- {self.name} "
    

class BookingInquiry(models.Model):
    full_name = models.CharField(max_length=100)
    email = models.EmailField()
    phone_number = models.CharField(max_length=20)
    address = models.CharField(max_length=255,blank=True)
    event_name = models.CharField(max_length=100)
    event_category = models.ForeignKey(Category, on_delete=models.SET_NULL,null=True,blank=True)
    company_name = models.CharField(max_length=100,blank=True)
    company_address = models.CharField(max_length=255,blank=True)
    event_date = models.DateField()
    message = models.TextField(blank=True)
    class Meta:
        abstract = True

    def __str__(self):
        return f"- {self.full_name} {self.event_name} "


class VenueBookingInquiry(BookingInquiry):
    venue = models.ForeignKey(Venue, on_delete=models.SET_NULL, null=True)

class ArtistBookingInquiry(BookingInquiry):
    artist = models.ForeignKey(Artist, on_delete=models.CASCADE)


class ContactMessage(models.Model):
    full_name = models.CharField(max_length=100)
    email = models.EmailField()
    contact_number = models.CharField(max_length=20)
    subject = models.CharField(max_length=100)
    details = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.full_name} - {self.subject}"



    







    




