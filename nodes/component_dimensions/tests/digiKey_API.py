import json
import os
import requests
from openai import OpenAI
from dotenv import load_dotenv
from pathlib import Path
import sys

# Insert parent path for dotenv loading
sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))
load_dotenv()

# Load OpenAI API key (optional, if you want AI extraction)
openai_api_key = os.getenv('OPENAI_API_KEY')
client = OpenAI(api_key=openai_api_key) if openai_api_key else None

# Load DigiKey API credentials
DIGIKEY_CLIENT_ID = os.getenv('DIGIKEY_CLIENT_ID')
DIGIKEY_CLIENT_SECRET = os.getenv('DIGIKEY_CLIENT_SECRET')
if not DIGIKEY_CLIENT_ID or not DIGIKEY_CLIENT_SECRET:
    raise ValueError("DIGIKEY_CLIENT_ID or DIGIKEY_CLIENT_SECRET not found in environment variables.")

DIGIKEY_ACCOUNT_ID = os.getenv("DIGIKEY_ACCOUNT_ID")
if not DIGIKEY_ACCOUNT_ID:
    # For basic “public” product info you can often start with "0"
    DIGIKEY_ACCOUNT_ID = "0"


# API endpoints (use sandbox for testing)
api_base = 'https://sandbox-api.digikey.com'  # Change to 'https://api.digikey.com' for production
token_url = f'{api_base}/v1/oauth2/token'
product_details_url_template = f'{api_base}/products/v4/search/{{keyword}}/productdetails'


if "sandbox-api.digikey.com" in api_base:
    DIGIKEY_ACCOUNT_ID = "0"


def get_access_token():
    """
    Get OAuth 2.0 access token using client credentials flow.
    """
    print("\n=== Getting Access Token ===")
    print(f"Token URL: {token_url}")
    print(f"Client ID: {DIGIKEY_CLIENT_ID[:10]}..." if DIGIKEY_CLIENT_ID else "None")
    
    headers = {
        'Content-Type': 'application/x-www-form-urlencoded'  # Explicitly set for token request
    }
    
    data = {
        'client_id': DIGIKEY_CLIENT_ID,
        'client_secret': DIGIKEY_CLIENT_SECRET,
        'grant_type': 'client_credentials'
    }
    
    try:
        response = requests.post(token_url, headers=headers, data=data)
        print(f"Token Response Status: {response.status_code}")
        
        if response.status_code != 200:
            print(f"Token Response Body: {response.text}")
        
        response.raise_for_status()
        token_data = response.json()
        token = token_data['access_token']
        print(f"Access Token (first 20 chars): {token[:20]}...")
        return token
    except Exception as e:
        print(f"Error getting access token: {e}")
        if hasattr(e, 'response') and e.response is not None:
            print(f"Response text: {e.response.text}")
        raise

def fetch_product_details(manufacturer, part_number, access_token):
    """
    Fetch product details via ProductDetails API (adapted from docs).
    Uses the manufacturer part number as the keyword for direct lookup.
    Returns structured JSON with attributes, specs, etc.
    """
    print("\n=== Fetching Product Details ===")
    keyword = part_number  # Use part_number as keyword; alternatively, could use DigiKey part number if available
    product_details_url = product_details_url_template.format(keyword=keyword)

    print(f"API URL: {product_details_url}")
    headers = {
        "Authorization": f"Bearer {access_token}",
        "X-DIGIKEY-Client-Id": DIGIKEY_CLIENT_ID,
        "X-DIGIKEY-Locale-Site": "US",
        "X-DIGIKEY-Locale-Language": "en",
        "X-DIGIKEY-Locale-Currency": "USD",

        # Add BOTH:
        "X-DIGIKEY-Customer-Id": "0",          # per DigiKey 2-legged example :contentReference[oaicite:3]{index=3}
        "X-DIGIKEY-Account-Id": DIGIKEY_ACCOUNT_ID,  # required for 2-legged per swagger :contentReference[oaicite:4]{index=4}

        "Accept": "application/json",
    }

    
    print(f"\nRequest Headers:")
    for key, value in headers.items():
        if key == 'Authorization':
            print(f"  {key}: Bearer {value.split(' ')[1][:20] if ' ' in value else value[:20]}...")
        else:
            print(f"  {key}: {value}")
    
    try:
        response = requests.get(product_details_url, headers=headers)
        print(f"\nResponse Status Code: {response.status_code}")
        print(f"Response Headers:")
        for key, value in response.headers.items():
            print(f"  {key}: {value}")
        
        if response.status_code != 200:
            print(f"\nResponse Body:")
            print(response.text)
        
        response.raise_for_status()
        data = response.json()
        
        # The response is the product details directly
        print("\nProduct data fetched successfully.")
        return data
        
    except requests.exceptions.HTTPError as e:
        print(f"\nHTTP Error occurred: {e}")
        print(f"Status Code: {e.response.status_code}")
        print(f"Response Body: {e.response.text}")
        raise
    except Exception as e:
        print(f"\nUnexpected error: {e}")
        raise

def extract_attributes_with_openai(product_data):
    """
    Optional: Use OpenAI to refine/extract attributes if API data needs summarization.
    """
    if not client:
        return {}
    
    prompt = f"""
    Extract key product attributes from this JSON data for part '{product_data.get('ManufacturerPartNumber')}':
    Focus on description, specifications, dimensions, materials, etc.
    Output as JSON object.
    
    Data: {json.dumps(product_data, indent=2)}
    """
    
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": "You are a data extraction assistant."},
            {"role": "user", "content": prompt}
        ],
        response_format={"type": "json_object"}
    )
    return json.loads(response.choices[0].message.content)

def main():
    print("=== Starting DigiKey API Test ===\n")
    
    # Load input state from JSON file
    json_file = 'node_search_urls_state.json'
    if not os.path.exists(json_file):
        raise FileNotFoundError(f"{json_file} not found.")
    
    with open(json_file, 'r') as f:
        state = json.load(f)
    
    print(f"Loaded state from: {json_file}")
    manufacturer = state.get('manufacturer')
    part_number = state.get('part_number')
    print(f"Manufacturer: {manufacturer}")
    print(f"Part Number: {part_number}")
    
    access_token = get_access_token()
    product_data = fetch_product_details(manufacturer, part_number, access_token)
    
    if not product_data:
        print(f"No product data found for {manufacturer} {part_number}")
        return
    
    # Extract attributes (use API data directly or AI for refinement)
    attributes = {
        'Description': product_data.get('ProductDescription'),
        'Specifications': product_data.get('Parameters', []),  # List of dicts like {'Parameter': 'Value'}
        'Dimensions': {p['ParameterText']: p['ValueText'] for p in product_data.get('Parameters', []) if 'dimension' in p['ParameterText'].lower()},
        # Add more extractions as needed, e.g., 'Materials', 'Category'
    }
    
    # Optional AI refinement
    # attributes = extract_attributes_with_openai(product_data)
    
    state['attributes'].update(attributes)
    
    # Output
    print("Extracted Product Attributes:")
    print(json.dumps(attributes, indent=4))
    
    # Save updated state
    with open('updated_state.json', 'w') as f:
        json.dump(state, f, indent=4)

if __name__ == "__main__":
    main()