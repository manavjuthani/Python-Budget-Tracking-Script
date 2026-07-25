import db
import sync
import report

def main():
    db.create_tables()   # make sure tables exist (safe — IF NOT EXISTS)
    sync.run_sync()      # fetch new transactions from Plaid -> budget.db
    report.main()        # build report.html and pop it open

if __name__ == "__main__":
    main()