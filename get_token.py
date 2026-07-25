import plaid
from plaid.api import plaid_api
from plaid.model.sandbox_public_token_create_request import SandboxPublicTokenCreateRequest
from plaid.model.item_public_token_exchange_request import ItemPublicTokenExchangeRequest
from plaid.model.products import Products
from config import PLAID_CLIENT_ID, PLAID_SECRET

cfg = plaid.Configuration(
    host=plaid.Environment.Sandbox,
    api_key={"clientId": PLAID_CLIENT_ID, "secret": PLAID_SECRET},
)
client = plaid_api.PlaidApi(plaid.ApiClient(cfg))

# Link a sandbox bank 
pt = client.sandbox_public_token_create(SandboxPublicTokenCreateRequest(
    institution_id="ins_109508",                 
    initial_products=[Products("transactions")],
)).public_token

# exchange link token for access token (this sandbox one is a one time get)
access_token = client.item_public_token_exchange(
    ItemPublicTokenExchangeRequest(public_token=pt)
).access_token


print("ACCESS TOKEN:", access_token)           