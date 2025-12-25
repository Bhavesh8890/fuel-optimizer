
import pandas as pd
from uszipcode import SearchEngine
import os
import sys

def process_stations():
    input_file = 'fuel-prices-for-be-assessment.csv'
    output_file = 'fuel_prices_with_loc.csv'
    
    if not os.path.exists(input_file):
        print(f"Error: {input_file} not found.")
        return

    print("Reading CSV...")
    try:
        df = pd.read_csv(input_file)
    except Exception as e:
        print(f"Error reading CSV: {e}")
        return

    # print("Initializing SearchEngine...")
    # search = SearchEngine()

    print("Columns:", df.columns)
    
    df['City'] = df['City'].astype(str).str.strip()
    df['State'] = df['State'].astype(str).str.strip()
    
    unique_locations = df[['City', 'State']].drop_duplicates()
    print(f"Found {len(unique_locations)} unique locations.")
    # return

    print("Initializing SearchEngine...")
    # simple_zipcode=True is faster and smaller
    search = SearchEngine()
    
    loc_map = {}
    
    print("Geocoding locations...")
    for index, row in unique_locations.iterrows():
        city = row['City']
        state = row['State']
        key = (city, state)
        
        # Search
        try:
            # result = search.by_city_and_state(city, state)
            # by_city_and_state returns a list of zipcodes. We can take the first one's lat/lng, 
            # or try to get a centroid. 
            # Actually, uszipcode's `.by_city_and_state` returns Zipcode objects.
            res = search.by_city_and_state(city, state)
            if res:
                # Use the first result (usually the most central or primary zip)
                loc_map[key] = (res[0].lat, res[0].lng)
            else:
                # Fallback: maybe just search by city? Or strict search?
                # If fail, we can't map this city.
                # Currently we just log it.
                # print(f"Could not find coordinates for {city}, {state}")
                loc_map[key] = (None, None)
        except Exception as e:
            print(f"Error processing {city}, {state}: {e}")
            loc_map[key] = (None, None)

        if index % 100 == 0:
            print(f"Processed {index} locations...")

    print("Mapping coordinates back to main dataframe...")
    
    def get_lat(row):
        return loc_map.get((row['City'], row['State']), (None, None))[0]
    
    def get_lon(row):
        return loc_map.get((row['City'], row['State']), (None, None))[1]

    df['Latitude'] = df.apply(get_lat, axis=1)
    df['Longitude'] = df.apply(get_lon, axis=1)

    # Drop rows where lat/lon is missing
    original_len = len(df)
    df_clean = df.dropna(subset=['Latitude', 'Longitude'])
    print(f"Dropped {original_len - len(df_clean)} rows due to missing location data.")

    print(f"Saving to {output_file}...")
    df_clean.to_csv(output_file, index=False)
    print("Done.")

if __name__ == "__main__":
    process_stations()
