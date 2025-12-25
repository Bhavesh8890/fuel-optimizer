
#!/bin/bash

# Function to check if a command exists
command_exists () {
    type "$1" &> /dev/null ;
}

echo "Setting up Fuel Optimizer Environment..."

# Check Python
if ! command_exists python3 ; then
    echo "Error: python3 is not installed."
    exit 1
fi

# Check if preprocessed data exists
DATA_FILE="fuel_prices_with_loc.csv"
if [ ! -f "$DATA_FILE" ]; then
    echo "Data file '$DATA_FILE' not found."
    echo "Running preprocessing script (this may take 5-10 minutes)..."
    python3 preprocess_stations.py
    if [ $? -ne 0 ]; then
        echo "Error: Preprocessing failed."
        exit 1
    fi
    echo "Preprocessing complete."
else
    echo "Data file found."
fi

echo "Starting Django Server..."
python3 manage.py runserver
