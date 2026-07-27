import sqlite3
from config import DB_PATH

def create_tables():
    conn = sqlite3.connect(DB_PATH)
    
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            transaction_id TEXT PRIMARY KEY,
            account_id TEXT,
            amount REAL,
            currency TEXT,
            date TEXT,
            authorized_date TEXT,
            name TEXT,
            category TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sync_state (
        item_id TEXT PRIMARY KEY,
        cursor TEXT
        )
    """)
    
    # 4. Save changes and close the connection
    conn.commit()
    conn.close()
    # print("Table created successfully!")


def get_latest_cursor(item_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
    SELECT cursor from sync_state WHERE item_id = ?""", (item_id,)
    )
    row = cursor.fetchone()

    if row is not None:
        return row[0] 
    else:
        return None
    
    
def apply_updates(item_id, added, modified, removed, cursor):
    # insert added and modified transactions into transactions table
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # add transactions into table
    for transaction in added:
        cur.execute("""
        INSERT OR REPLACE INTO transactions (transaction_id, account_id, amount, currency, date, authorized_date, name, category)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (transaction.transaction_id, transaction.account_id, transaction.amount, transaction.iso_currency_code,
      str(transaction.date), transaction.authorized_date, transaction.name, transaction.personal_finance_category.primary))
        
    for transaction in modified:
        cur.execute("""
        INSERT OR REPLACE INTO transactions (transaction_id, account_id, amount, currency, date, authorized_date, name, category)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (transaction.transaction_id, transaction.account_id, transaction.amount, transaction.iso_currency_code,
      str(transaction.date), transaction.authorized_date, transaction.name, transaction.personal_finance_category.primary))
        
    for transaction in removed:
        cur.execute("""
        DELETE FROM transactions WHERE transaction_id = ?
        """, (transaction.transaction_id,))

    cur.execute("""
    INSERT OR REPLACE INTO sync_state (item_id, cursor)
    VALUES (?, ?)
    """, (item_id, cursor))

    conn.commit()
    conn.close()
        
    


if __name__ == "__main__":
    create_tables()