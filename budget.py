import openpyxl
import csv
from openai import OpenAI


import os
from dotenv import load_dotenv
load_dotenv(dotenv_path="/Users/manavjuthani/Desktop/Projects/Budgeting/openai.env")



# Read in csv file (in main)
def readExpenses(filename):
    fileStr = str(filename)
    budgetMonth = fileStr[0:2]
    budgetSheet = openpyxl.load_workbook("Budget Tracking.xlsx")
    currentSheet = budgetSheet.active

    # Remove non-current month data
    with open(filename, newline = '') as csvfile, open('edited_csv', 'w') as edited_csv:
        writer = csv.writer(edited_csv)
        reader = csv.reader(csvfile, delimiter=',')
        data = list(reader)
        data.pop(0)
        for row in data:
            month = row[2][:2]
            # print(month[0])
            if isinstance(month[1], int) == False:
                month = int(month[0])
                if int(month) == int(budgetMonth):
                    writer.writerow(row)
            else:
                if int(month) == int(budgetMonth):
                    writer.writerow(row)
        csvfile.close()
        edited_csv.close()

    # Open edited csv file data in read mode
    with open("edited_csv", newline= '') as edited_csv:
        reader = csv.reader(edited_csv, delimiter = ',')
        usable_data = list(reader)

# Find first empty row and append to there
    currentRow = None
    startRow = 5
    endRow = 63
    for row in range(startRow, endRow):
        rowValue = currentSheet.cell(row=row, column = 2)
        if rowValue.value is None:
            currentRow = row
            break

    print("Current row start at row:", currentRow)

    # Input rows into excel sheet 
    for row in usable_data:
        currentSheet.cell(row = currentRow, column = 2).value = row[2]
        print(row)
        currentSheet.cell(row = currentRow, column = 3).value = row[4].capitalize()
        currentSheet.cell(row = currentRow, column = 4).value = row[6].replace("-", " ")
        currentRow += 1

    currentCategoryCol =  5
    currentCategoryRow = 5
    for row in usable_data:
        transactionName = currentSheet.cell(row = currentCategoryRow, column = 3).value
        currentSheet.cell(row = currentCategoryRow, column = currentCategoryCol).value = classifyTransaction(transactionName)
        currentCategoryRow += 1
        print(transactionName)
       
    

    budgetSheet.save("Budget Tracking.xlsx")


def classifyTransaction(transaction):
    client = OpenAI(
    api_key=os.environ.get("OPENAI_API_KEY"),  
    )

    chat_completion = client.chat.completions.create(
            messages=[
                {
                    "role": "user",
                    "content": f"Classify this transactions among the categories Gas, Clothing, Food, Subscriptions, Groceries, or Other. Please only return the message as the chosen category: {transaction}" ,
                }
            ],
            model="gpt-4o-mini",
        )

    category = chat_completion.choices[0].message.content
    return category



# Main function 
if __name__ == "__main__":
    # print(os.getenv("OPENAI_API_KEY"))
    #I
    readExpenses("01_26.csv") #add the name of your file here
