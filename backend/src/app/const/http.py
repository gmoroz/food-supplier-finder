"""HTTP-константы."""

API_PREFIX = "/api/v1"
ROUTE_NOT_FOUND_MESSAGE = "Route not found"

VALIDATION_ERROR_MESSAGE = "Request validation failed"
REGION_NOT_IN_DIRECTORY_MESSAGE = "Выберите город или регион из списка"
METHOD_NOT_ALLOWED_MESSAGE = "Method not allowed"
CONFLICT_MESSAGE = "Conflict"
INTERNAL_ERROR_MESSAGE = "Internal Server Error"

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}
