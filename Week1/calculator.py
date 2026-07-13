def display_menu():
    print("Select an operation:")
    print("1. Add")
    print("2. Subtract")
    print("3. Multiply")
    print("4. Divide")
    print("5. Power")
    print("6. Square Root")
    print("7. Percentage")
    print("8. Exit")
    

def get_numbers():
    while True:
        try:
            count = int(input("how many numbers do you want to input? "))
            if count <= 0:
                print("Please enter a positive integer.")
                continue
            break
        except ValueError:
            print("Invalid input. Please enter a valid integer.")
        
    numbers = []
    for i in range(count):
        while True:
            try:
                num = float(input(f"Enter number {i + 1}: "))
                numbers.append(num)
                break
            except ValueError:
                print("Invalid input. Please enter a valid number.")
    
    return numbers

def add(numbers):
    return sum(numbers)

def subtract(numbers):
    result = numbers[0]
    for num in numbers[1:]:
        result -= num
    return result

def multiply(numbers):
    result = 1
    for num in numbers:
        result *= num
    return result

def divide(numbers):
    result = numbers[0]
    for num in numbers[1:]:
        if num == 0:
            print("Error: Division by zero is not allowed.")
            return None
        result /= num
    return result

def power(numbers):
    if len(numbers) != 2:
        print("Error: Power operation requires exactly two numbers.")
        return None
    base, exponent = numbers
    return base ** exponent

def square_root(numbers):
    if len(numbers) != 1:
        print("Error: Square root operation requires exactly one number.")
        return None
    num = numbers[0]
    if num < 0:
        print("Error: Cannot calculate square root of a negative number.")
        return None
    return num ** 0.5

def percentage(numbers):
    if len(numbers) != 2:
        print("Error: Percentage operation requires exactly two numbers.")
        return None
    part, whole = numbers
    if whole == 0:
        print("Error: Cannot calculate percentage with a whole of zero.")
        return None
    return (part / whole) * 100





def main():
    while True:
        display_menu()
        choice = input("Enter your choice (1-8): ")

        if choice == '8':
            print("Exiting the calculator. Goodbye!")
            break

        if choice in ['1', '2', '3', '4', '5', '6', '7']:
            numbers = get_numbers()

            if choice == '1':
                result = add(numbers)
                print(f"The sum is: {result}")
            elif choice == '2':
                result = subtract(numbers)
                print(f"The difference is: {result}")
            elif choice == '3':
                result = multiply(numbers)
                print(f"The product is: {result}")
            elif choice == '4':
                result = divide(numbers)
                if result is not None:
                    print(f"The quotient is: {result}")
            elif choice == '5':
                result = power(numbers)
                if result is not None:
                    print(f"The result of power operation is: {result}")
            elif choice == '6':
                result = square_root(numbers)
                if result is not None:
                    print(f"The square root is: {result}")
            elif choice == '7':
                result = percentage(numbers)
                if result is not None:
                    print(f"The percentage is: {result}%")
        else:
            print("Invalid choice. Please select a valid operation.")
            
if __name__ == "__main__":
    main()