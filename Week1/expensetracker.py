from datetime import datetime
import json


FILENAME = "expenses.json"

def DisplayMenu():
    print("Expense Tracker Menu:")
    print("1. Add Expense")
    print("2. View Expenses")
    print("3. Delete Expense")
    print("4. Save to JSON file")
    print("5. Load from JSON file")
    print("6. Total Expenses")
    print("7. Edit expenses")
    print("8. Exit")


def add_expense(expenses):
    while True:
        try:
            amount = float(input("Enter the expense amount: "))
            if amount < 0:
                print("Please enter a positive amount.")
                continue
            break
        except ValueError:
            print("Invalid input. Please enter a valid number.")
        
    description = input("Enter the expense description: ")
    category = input("Enter the expense category: ")
    date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    expenses.append({"amount": amount, "description": description, "category": category, "date": date})
    save_to_json_file(expenses, FILENAME)
    
    
def view_expenses(expenses):
    if not expenses:
        print("No expenses recorded.")
        return
    print("Expenses:")
    for i, expense in enumerate(expenses):
        print(f"{i + 1}. Amount: {expense['amount']}, Description: {expense['description']}, Category: {expense['category']}, Date: {expense['date']}")
        
    
def delete_expense(expenses):
    if not expenses:
        print("No expenses recorded.")
        return
    view_expenses(expenses)
    while True:
        try:
            index = int(input("Enter the expense number to delete: ")) - 1
            if index < 0 or index >= len(expenses):
                print("Invalid expense number. Please try again.")
                continue
            break
        except ValueError:
            print("Invalid input. Please enter a valid integer.")
    
    deleted_expense = expenses.pop(index)
    print(f"Deleted expense: Amount: {deleted_expense['amount']}, Description: {deleted_expense['description']}, Category: {deleted_expense['category']}, Date: {deleted_expense.get('date', 'N/A')}")
    save_to_json_file(expenses, FILENAME)
    
    
def save_to_json_file(expenses, filename):
    with open(filename, 'w', encoding='utf-8') as file:
        json.dump(expenses, file, indent=2)


def load_from_json_file(filename):
    expenses = []
    try:
        with open(filename, 'r', encoding='utf-8') as file:
            expenses = json.load(file)
    except FileNotFoundError:
        print(f"No file named '{filename}' found. Starting with an empty expense list.")
    except json.JSONDecodeError:
        print(f"File '{filename}' is empty or corrupted. Starting with an empty expense list.")
    return expenses



def total_expenses(expenses):
    total = sum(expense['amount'] for expense in expenses)
    print(f"Total Expenses: {total}")
    

def edit_expense(expenses):
    if not expenses:
        print("No expenses recorded.")
        return
    view_expenses(expenses)
    while True:
        try:
            index = int(input("Enter the expense number to edit: ")) - 1
            if index < 0 or index >= len(expenses):
                print("Invalid expense number. Please try again.")
                continue
            break
        except ValueError:
            print("Invalid input. Please enter a valid integer.")
    
    expense = expenses[index]
    print(f"Editing expense: Amount: {expense['amount']}, Description: {expense['description']}, Category: {expense['category']}, Date: {expense.get('date', 'N/A')}")
    
    while True:
        try:
            new_amount = float(input(f"Enter new amount (current: {expense['amount']}): "))
            if new_amount < 0:
                print("Please enter a positive amount.")
                continue
            break
        except ValueError:
            print("Invalid input. Please enter a valid number.")
    
    new_description = input(f"Enter new description (current: {expense['description']}): ")
    new_category = input(f"Enter new category (current: {expense['category']}): ")
    
    expense['amount'] = new_amount
    expense['description'] = new_description
    expense['category'] = new_category
    
    save_to_json_file(expenses, FILENAME)
    print("Expense updated successfully.")

def main():
    expenses = []
    
    expenses = load_from_json_file(FILENAME)
    
    while True:
        DisplayMenu()
        choice = input("Enter your choice (1-7): ")
        
        if choice == '1':
            add_expense(expenses)
        elif choice == '2':
            view_expenses(expenses)
        elif choice == '3':
            delete_expense(expenses)
        elif choice == '4':
            save_to_json_file(expenses, FILENAME)
            print(f"Expenses saved to {FILENAME}.")
        elif choice == '5':
            expenses = load_from_json_file(FILENAME)
            print(f"Expenses loaded from {FILENAME}.")
        elif choice == '6':
            total_expenses(expenses)
        elif choice == '7':
            edit_expense(expenses)
        elif choice == '8':
            print("Exiting Expense Tracker. Goodbye!")
            break
        else:
            print("Invalid choice. Please try again.")
            
if __name__ == "__main__":
    main()
            