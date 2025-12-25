
from rest_framework.views import APIView
from rest_framework.response import Response
from .services import RouteService

class RouteView(APIView):
    def get(self, request):
        start = request.query_params.get('start')
        finish = request.query_params.get('finish')
        
        if not start or not finish:
            return Response({"error": "Please provide start and finish parameters"}, status=400)

        route_service = RouteService()
        try:
            result = route_service.calculate_route(start, finish)
        except Exception as e:
             return Response({"error": str(e)}, status=500)
        
        if result and "error" in result:
            return Response(result, status=400)
            
        return Response(result)
