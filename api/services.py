
import pandas as pd
import numpy as np
from geopy.distance import geodesic
import requests
import os
import math

class FuelStationService:
    _instance = None
    _df = None

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = FuelStationService()
        return cls._instance

    def __init__(self):
        # Allow loading from specific path, otherwise default
        self.filepath = 'fuel_prices_with_loc.csv'
        self.load_data()

    def load_data(self):
        if not os.path.exists(self.filepath):
            print("Processed fuel data not found. Please run preprocess_stations.py first.")
            self._df = pd.DataFrame()
            return

        self._df = pd.read_csv(self.filepath)
        # Ensure lat/lon are floats
        self._df['Latitude'] = pd.to_numeric(self._df['Latitude'], errors='coerce')
        self._df['Longitude'] = pd.to_numeric(self._df['Longitude'], errors='coerce')
        self._df['Retail Price'] = pd.to_numeric(self._df['Retail Price'], errors='coerce')
        self._df = self._df.dropna(subset=['Latitude', 'Longitude', 'Retail Price'])

    def find_best_stations(self, lat, lon, radius_miles=20, limit=5):
        """
        Find cheapest stations within radius_miles of (lat, lon).
        """
        if self._df is None or self._df.empty:
            return []

        # 1 degree lat is ~69 miles. 1 degree lon varies but roughly similar.
        # Filter strictly first
        deg_radius = radius_miles / 60.0 # Rough approximation
        
        min_lat = lat - deg_radius
        max_lat = lat + deg_radius
        min_lon = lon - deg_radius
        max_lon = lon + deg_radius

        candidates = self._df[
            (self._df['Latitude'] >= min_lat) & 
            (self._df['Latitude'] <= max_lat) &
            (self._df['Longitude'] >= min_lon) & 
            (self._df['Longitude'] <= max_lon)
        ].copy()

        if candidates.empty:
            return []

        # Vectorized Haversine
        def haversine_np(lon1, lat1, lon2, lat2):
            lon1, lat1, lon2, lat2 = map(np.radians, [lon1, lat1, lon2, lat2])
            dlon = lon2 - lon1
            dlat = lat2 - lat1
            a = np.sin(dlat/2.0)**2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon/2.0)**2
            c = 2 * np.arcsin(np.sqrt(a))
            miles = 6371 * c * 0.621371
            return miles

        candidates['Distance'] = haversine_np(
            lon, lat, 
            candidates['Longitude'].values, candidates['Latitude'].values
        )

        # Filter by radius
        candidates = candidates[candidates['Distance'] <= radius_miles]
        
        if candidates.empty:
            return []

        # Sort by Price first, then Distance
        # We want the cheapest. The user said "optimal mostly means cost effective"
        candidates = candidates.sort_values(by=['Retail Price', 'Distance'])
        
        return candidates.head(limit).to_dict('records')


class RouteService:
    def __init__(self):
        self.station_service = FuelStationService.get_instance()
        self.max_range_miles = 500
        self.mpg = 10
        # OSRM Public Demo Server
        # NOTE: For frequent use, one should use their own instance or a paid provider like Mapbox.
        self.osrm_base_url = "http://router.project-osrm.org/route/v1/driving"
        self.nominatim_url = "https://nominatim.openstreetmap.org/search"
        self.headers = {'User-Agent': 'FuelOptimizerApp/1.0'}

    def geocode(self, query):
        params = {
            'q': query,
            'format': 'json',
            'limit': 1,
            'countrycodes': 'us'
        }
        resp = requests.get(self.nominatim_url, params=params, headers=self.headers)
        data = resp.json()
        if data:
            return float(data[0]['lat']), float(data[0]['lon']), data[0]['display_name']
        return None, None, None

    def get_osrm_route(self, start_coords, end_coords):
        # coordinates string: lon,lat;lon,lat
        coords_str = f"{start_coords[1]},{start_coords[0]};{end_coords[1]},{end_coords[0]}"
        url = f"{self.osrm_base_url}/{coords_str}"
        params = {
            'overview': 'full',
            'geometries': 'geojson',
            'steps': 'true'
        }
        resp = requests.get(url, params=params)
        if resp.status_code == 200:
            return resp.json()
        return None

    def calculate_route(self, start_location, finish_location):
        # 1. Geocode
        start_lat, start_lon, start_name = self.geocode(start_location)
        end_lat, end_lon, end_name = self.geocode(finish_location)

        if not start_lat or not end_lat:
            return {"error": "Could not geocode locations"}

        # 2. Get Route
        route_data = self.get_osrm_route((start_lat, start_lon), (end_lat, end_lon))
        if not route_data or 'routes' not in route_data:
            return {"error": "Could not find route"}

        route = route_data['routes'][0]
        summary_distance_meters = route['distance'] # Total distance
        geometry = route['geometry']['coordinates'] # List of [lon, lat]

        total_distance_miles = summary_distance_meters * 0.000621371
        
        # 3. Optimize Stops
        # Strategy: Traverse the route coordinates.
        # Accumulate distance. Keep track of fuel (miles remaining).
        # We start with full tank (500 miles).
        # When fuel < threshold (e.g. 50 miles buffer), we MUST have refueled.
        # We look for the best station in the window of [Distance-Travelled + Range - Buffer, Distance-Travelled + Range].
        # Actually, simpler:
        # If total_distance < 500, no stops needed.
        # Else, we need to stop. We should plan stops such that we extend our range as cheaply as possible.
        # But looking ahead is complex. Greedy strategy:
        # Drive until we are close to empty (e.g. 450 miles). Find cheapest station nearby. Refuel. Repeat.
        
        stops = []
        current_fuel_cost = 0.0
        
        # We need accurate distance between points in the polyline to track progress.
        # OSRM 'steps' gives maneuvers, but geometry is just points.
        # We can calculate distance between consecutive points.
        
        dist_accumulated = 0.0
        dist_since_last_refuel = 0.0
        fuel_range_miles = 500.0
        safety_buffer = 50.0  # Search for fuel when we've done 450 miles

        coords_miles = [] # [(lat, lon, dist_from_start)]
        
        # Pre-calculate distances along path to make seeking easier
        curr_dist = 0.0
        prev_pt = geometry[0] # lon, lat
        
        # Sample points to reduce computation? Geometry can be thousands of points.
        # We'll just iterate, adding distance.
        
        search_radius = 20 # miles deviation allowed

        last_stop_distance = 0.0
        
        # Helper to get dist
        def get_dist(p1, p2):
            # p: [lon, lat]
            # haversine expects [lat, lon] usually or we swap
            # geodesic expects (lat, lon)
            return geodesic((p1[1], p1[0]), (p2[1], p2[0])).miles

        # It might be faster to not calculate EVERY segment, but since we need to know exactly when we hit 450 miles...
        # We can skip points if segments are small.
        
        points_with_dist = []
        travelled = 0.0
        points_with_dist.append({'lat': geometry[0][1], 'lon': geometry[0][0], 'dist': 0.0})
        
        for i in range(1, len(geometry)):
            p1 = geometry[i-1]
            p2 = geometry[i]
            d = get_dist(p1, p2)
            travelled += d
            points_with_dist.append({'lat': p2[1], 'lon': p2[0], 'dist': travelled})

        # Now simulate driving
        # We are at 0. Fuel = 500.
        # We need to reach 'travelled' (total).
        
        current_pos_idx = 0
        last_refuel_dist = 0.0
        
        while last_refuel_dist + fuel_range_miles < total_distance_miles:
            # We cannot make it to the end. We need a stop.
            # Best stop is between [last_refuel + 0, last_refuel + 500]
            # More specifically, we want to drive as far as possible? Not necessarily, we want the CHEAPEST.
            # But we must stop before last_refuel + 500.
            # So search window: [last_refuel + 400, last_refuel + 500].
            # If no stations there, back off to [last_refuel + 300, last_refuel + 500].
            # For simplicity, let's look in [last_refuel + 350, last_refuel + 490].
            
            search_start_dist = last_refuel_dist + 350
            search_end_dist = last_refuel_dist + 490 # leave 10 mile margin
            
            # Find route points in this range
            candidates_points = [p for p in points_with_dist if search_start_dist <= p['dist'] <= search_end_dist]
            
            # If no points in this range (e.g. huge jump in distance? unlikely) or we are past end?
            if not candidates_points:
                # Try wider range if we are desperate?
                candidates_points = [p for p in points_with_dist if last_refuel_dist < p['dist'] <= last_refuel_dist + 500]
            
            if not candidates_points:
                # We are stuck? Or maybe close to end?
                # Check if we can just reach end?
                if last_refuel_dist + 500 >= total_distance_miles:
                    break
                else:
                    # Error: cannot find path
                    return {"error": "Cannot find fuel stations on route"}

            # Sample some points in the candidate range to query
            # (We don't want to query station service 100 times)
            # Pick 5 equidistant points
            step = max(1, len(candidates_points) // 5)
            search_locations = candidates_points[::step]
            
            best_station = None
            lowest_price = float('inf')
            
            for loc in search_locations:
                stations = self.station_service.find_best_stations(loc['lat'], loc['lon'], radius_miles=search_radius)
                for s in stations:
                    if s['Retail Price'] < lowest_price:
                        lowest_price = s['Retail Price']
                        best_station = s
                        # Also keep track of exactly WHERE on route we stop?
                        # We assume we stop at the closest point to the station.
            
            if best_station:
                # Calculate cost since last refuel?
                # Actually, cost is: Gallons needed = (Distance since last fill) / 10 mpg.
                # BUT, technically we only assume we fill up what we used?
                # Or we fill up FULL? The problem says "optimal location to fuel up... total money spent".
                # Standard VRP assumption: arrive, fill explicitly what is needed or fill to full.
                # Usually: fill to full.
                # Cost = (Gallons to Fill) * Price.
                # Gallons to Fill = (Consumed since last fill) / MPG.
                # Wait, if we fill up at mile 450, we consumed 45 gallons. We pay 45 * Price. Tnak is full.
                # Then we drive.
                
                # Where exactly did we stop?
                # We stopped near the station. Approximate 'stop distance' on route.
                # Let's say stop_dist is the distance of the 'loc' that found it?
                # Or re-calculate dist of station projection on line?
                # Let's approximate stop distance as the distance of the route point we searched from.
                # But we searched from multiple.
                # We should find which route point is closest to the best_station.
                
                # Find closest point on route to best_station
                # Optimization: just use the search locations again
                closest_p = min(search_locations, key=lambda p: get_dist([p['lon'], p['lat']], [best_station['Longitude'], best_station['Latitude']]))
                
                dist_at_stop = closest_p['dist']
                miles_driven = dist_at_stop - last_refuel_dist
                gallons = miles_driven / self.mpg
                cost = gallons * best_station['Retail Price']
                
                current_fuel_cost += cost
                stops.append({
                    "station": best_station['Truckstop Name'],
                    "city": best_station['City'],
                    "state": best_station['State'],
                    "price_per_gallon": best_station['Retail Price'],
                    "gallons": round(gallons, 2),
                    "cost": round(cost, 2),
                    "latitude": best_station['Latitude'],
                    "longitude": best_station['Longitude']
                })
                
                last_refuel_dist = dist_at_stop
            else:
                # No station found!
                # This could happen in remote areas.
                return {"error": f"No fuel stations found around mile {last_refuel_dist + 400}"}

        # Finally, calculate cost to finish?
        # "Total money spent on fuel".
        # Assuming we start full.
        # We don't necessarily need to be full at destination.
        # So we only pay for fuel we put IN the tank.
        # We filled up at stops.
        # The fuel used AFTER the last stop to the destination is NOT paid for in this trip logic unless we refill at destination.
        # usually "money spent on fuel" means money spent at pumps.
        # So whatever we filled.
        
        return {
            "start": start_name,
            "finish": end_name,
            "total_distance_miles": round(total_distance_miles, 2),
            "total_cost": round(current_fuel_cost, 2),
            "stops": stops,
            "route_geometry": geometry # Mapbox/Leaflet can draw this
        }
