"""HTTP-константы."""

API_PREFIX = "/api/v1"
ROUTE_NOT_FOUND_MESSAGE = "Route not found"

ITEM_NOT_FOUND_MESSAGE = "Item not found"

VALIDATION_ERROR_MESSAGE = "Request validation failed"
METHOD_NOT_ALLOWED_MESSAGE = "Method not allowed"
CONFLICT_MESSAGE = "Conflict"
INTERNAL_ERROR_MESSAGE = "Internal Server Error"

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}
