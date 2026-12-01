"""Domain-specific exceptions for the RaftarExpress platform."""


class RaftarExpressError(Exception):
    """Base exception for all platform errors."""


class ConfigurationError(RaftarExpressError):
    """Raised when required configuration is missing or invalid."""


class GeospatialError(RaftarExpressError):
    """Raised for invalid coordinates, CRS errors, or road network failures."""


class RoutingError(RaftarExpressError):
    """Raised when route or matrix computation fails."""


class UnreachableRouteError(RoutingError):
    """Raised when no drivable route exists between coordinates."""


class GeocodingError(RaftarExpressError):
    """Raised when geocoding fails or external service is unavailable."""


class AddressParsingError(RaftarExpressError):
    """Raised when address parsing fails validation."""


class DatabaseError(RaftarExpressError):
    """Raised on database connectivity or persistence errors."""
