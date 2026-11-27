// Frontend and Django share the Vercel deployment domain; API requests use
// same-origin paths routed to the backend service by the root vercel.json.
export const BASE_URL = "";

export const mediaUrl = (path) => {
  if (!path) return "";
  if (path.startsWith("http://") || path.startsWith("https://")) return path;
  return `${BASE_URL}${path.startsWith("/") ? "" : "/"}${path}`;
};
