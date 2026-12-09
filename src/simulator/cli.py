
from src.machine.mealy_machine import MealyMachine
from src.machine.alphabets import InputSymbol, OutputSymbol


OUTPUT_DESCRIPTIONS = {
    OutputSymbol.SEND_SMS:
        "Request OTP issuance (simulation only).",

    OutputSymbol.GRANT_ACC:
        "Grant access (simulated).",

    OutputSymbol.DENY:
        "Deny the current authentication attempt.",

    OutputSymbol.LOCK_WARN:
        "Deny the attempt and send a warning notification (simulated).",

    OutputSymbol.LOCK_ACC:
        "Deny the attempt, send a notification, and lock the account (simulated).",

    OutputSymbol.NA:
        "No additional action.",
}


def display_welcome() -> None:
    """Display the simulator introduction and available commands."""

    print("=" * 55)
    print("       OTP ATTEMPT LIMITER - MEALY MACHINE")
    print("=" * 55)

    print("\nAvailable input symbols:")

    for symbol in InputSymbol:
        print(f"  - {symbol.value}")

    print("\nEnter EXIT or QUIT to stop the simulator.")
    print("=" * 55)


def run_cli() -> None:
    """Run the interactive OTP Mealy machine simulator."""

    machine = MealyMachine()

    display_welcome()

    print(f"\nInitial machine state: {machine.current_state.value}")

    while True:
        try:
            user_input = input("\nEnter input symbol: ").strip()

        except (EOFError, KeyboardInterrupt):
            print("\n\nSimulator stopped.")
            break

        # EXIT and QUIT are CLI commands, not machine inputs.
        if user_input.upper() in {"EXIT", "QUIT"}:
            print("\nSimulator stopped.")
            break

        # Convert the user's text into a valid input symbol.
        try:
            input_symbol = InputSymbol(user_input.upper())

        except ValueError:
            print("\nInvalid input symbol.")
            print("Please enter one of the five available inputs.")
            continue

        # Process the input using the Mealy machine.
        result = machine.process(input_symbol)

        # Display the complete operation.
        print("\n" + "-" * 55)
        print("MACHINE EXECUTION RESULT")
        print("-" * 55)

        print(f"Current state : {result.current_state.value}")
        print(f"Input symbol  : {result.input_symbol.value}")
        print(f"Output symbol : {result.output.value}")
        print(f"Output meaning: {OUTPUT_DESCRIPTIONS[result.output]}")
        print(f"Next state    : {result.next_state.value}")

        print("-" * 55)
        print(f"Updated machine state: {machine.current_state.value}")


if __name__ == "__main__":
    run_cli()
