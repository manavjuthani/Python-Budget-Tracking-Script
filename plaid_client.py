import plaid
from plaid.api import plaid_api

# 1. Define configuration settings
configuration = plaid.Configuration(
    host=plaid.Environment.Sandbox,  # Options: Sandbox, Development, Production
    api_key={
        'clientId': '6a2bb34f79c3dd000d1a73f4',
        'secret': '6b38bd6ee307b0b57704e0390bfc83',
    }
)

# 2. Establish the base API connection
api_client = plaid.ApiClient(configuration)

# 3. Initialize the Plaid API instance to call endpoints
client = plaid_api.PlaidApi(api_client)