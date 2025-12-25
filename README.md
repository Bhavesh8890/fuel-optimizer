
# Fuel Optimizer API

This Django application calculates the optimal heating route between two locations in the USA, suggesting cost-effective fuel stops.

## Requirements
- Python 3.9+
- Django 4.2+
- Packages: `djangorestframework`, `pandas`, `requests`, `geopy`, `uszipcode`, `sqlalchemy-mate`

## Setup

1. **Install Dependencies**
   ```bash
   pip install django djangorestframework requests geopy pandas uszipcode==0.2.6 sqlalchemy-mate==1.4.28.1 numpy
   ```

2. **Preprocess Fuel Data**
   The application requires geocoded fuel station data. Run the preprocessing script to generate `fuel_prices_with_loc.csv`. This uses `uszipcode` to map cities to coordinates.
   ```bash
   python3 preprocess_stations.py
   ```
   *Note: This process takes a few minutes as it geocodes ~3900 unique locations.*

3. **Run the Server**
   ```bash
   python3 manage.py runserver
   ```

## Usage

### Endpoint: `/api/route`
**Method:** `GET`
**Parameters:**
- `start`: Starting location (e.g. "New York, NY")
- `finish`: Destination (e.g. "Austin, TX")

**Example Request:**
```
GET http://127.0.0.1:8000/api/route?start=New%20York,%20NY&finish=Austin,%20TX
```

**Response:**
```json
{
  "start": "New York, NY",
  "finish": "Austin, TX",
  "total_distance_miles": 1742.5,
  "total_cost": 215.40,
  "stops": [
    {
      "station": "Station Name",
      "city": "City",
      "state": "State",
      "price_per_gallon": 2.99,
      "gallons": 45.0,
      "cost": 134.55,
      "latitude": 35.1,
      "longitude": -85.2
    },
    ...
  ],
  "route_geometry": [...]
}
```

## Testing
Run the provided test script to see a demo:
```bash
python3 test_api.py "New York, NY" "Los Angeles, CA"
```
