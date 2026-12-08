from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .planner import TripRequest, corridor_heatmap, plan_trip
from .providers import PlaceNotFound, ProviderError, get_provider
from .serializers import TripSerializer
from .weather import WeatherUnavailable


@api_view(["GET"])
def health(request):
    return Response({"status": "ok"})


def run(request, action):
    serializer = TripSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    trip = TripRequest(**serializer.validated_data)
    try:
        return Response(action(trip))
    except PlaceNotFound as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    except WeatherUnavailable as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
    except ProviderError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)


@api_view(["POST"])
def plan(request):
    return run(request, plan_trip)


@api_view(["POST"])
def corridor(request):
    return run(request, corridor_heatmap)


@api_view(["GET"])
def suggest(request):
    query = request.query_params.get("q", "").strip()
    if len(query) < 3:
        return Response({"suggestions": []})
    try:
        return Response({"suggestions": get_provider().suggest(query)})
    except ProviderError:
        return Response({"suggestions": []})
