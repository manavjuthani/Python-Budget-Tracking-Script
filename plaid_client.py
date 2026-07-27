import plaid
from plaid.api import plaid_api
import config

clientId = config.PLAID_CLIENT_ID
secret = config.PLAID_SECRET

# 1. Define configuration settings
configuration = plaid.Configuration(
    host=plaid.Environment.Sandbox,  # Options: Sandbox, Development, Production
    api_key={
        'clientId': clientId,
        'secret': secret,
    }
)

# 2. Establish the base API connection
api_client = plaid.ApiClient(configuration)

# 3. Initialize the Plaid API instance to call endpoints
client = plaid_api.PlaidApi(api_client)