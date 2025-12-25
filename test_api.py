
import requests
import json
import time
import sys

def test_route(start, finish):
    url = "http://127.0.0.1:8000/api/route"
    params = {"start": start, "finish": finish}
    print(f"Requesting route from {start} to {finish}...")
    start_time = time.time()
    try:
        resp = requests.get(url, params=params)
        duration = time.time() - start_time
        
        print(f"Status: {resp.status_code}")
        print(f"Time: {duration:.2f}s")
        if resp.status_code == 200:
            data = resp.json()
            # print(json.dumps(data, indent=2))
            
            print(f"Route: {data.get('start')} -> {data.get('finish')}")
            print(f"Total Distance: {data.get('total_distance_miles')} miles")
            print(f"Total Fuel Cost: ${data.get('total_cost')}")
            
            stops = data.get('stops', [])
            print(f"Number of Stops: {len(stops)}")
            for i, stop in enumerate(stops):
                print(f"  Stop {i+1}: {stop['station']} ({stop['city']}, {stop['state']}) - ${stop['price_per_gallon']}/gal - Added {stop['gallons']} gals - Cost ${stop['cost']}")
        else:
            print(f"Error: {resp.text}")
    except Exception as e:
        print(f"Failed to connect: {e}")

if __name__ == "__main__":
    if len(sys.argv) > 2:
        test_route(sys.argv[1], sys.argv[2])
    else:
        test_route("New York, NY", "Austin, TX")
