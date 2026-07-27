from plaid.model.transactions_sync_request import TransactionsSyncRequest
from plaid_client import client
from config import PLAID_ACCESS_TOKEN
import db


# Provide a cursor from your database if you've previously
# received one for the Item. Leave null if this is your
# first sync call for this Item. The first request will
# return a cursor.

def run_sync():
    item_id = "my_bank"
    cursor = db.get_latest_cursor(item_id) or ""
    added, modified, removed = [], [], []
    has_more = True
    while has_more:
        request = TransactionsSyncRequest(access_token=PLAID_ACCESS_TOKEN, cursor=cursor)
        response = client.transactions_sync(request)
        added.extend(response['added'])
        modified.extend(response['modified'])
        removed.extend(response['removed'])
        has_more = response['has_more']
        cursor = response['next_cursor']
    db.apply_updates(item_id, added, modified, removed, cursor)




if __name__ == "__main__":
    run_sync()