
import unittest
from io import StringIO
from contextlib import redirect_stdout
from unittest.mock import patch

from src.simulator.cli import run_cli


class TestCLI(unittest.TestCase):

    def run_cli_with_inputs(self, inputs):
        """Run the CLI with simulated user inputs and capture its output."""

        captured_output = StringIO()

        with patch("builtins.input", side_effect=inputs):
            with redirect_stdout(captured_output):
                run_cli()

        return captured_output.getvalue()

    def test_cli_processes_consecutive_inputs(self):
        """The CLI must correctly process a sequence of machine inputs."""

        output = self.run_cli_with_inputs([
            "REQ_OTP",
            "OTP_BAD",
            "RESEND",
            "EXIT",
        ])

        self.assertIn("Output symbol : SEND_SMS", output)
        self.assertIn("Output symbol : DENY", output)
        self.assertIn("Updated machine state: W1_T3", output)
        self.assertIn("Simulator stopped.", output)

    def test_invalid_input_does_not_change_machine_state(self):
        """An invalid input must be rejected without processing a transition."""

        output = self.run_cli_with_inputs([
            "INVALID_INPUT",
            "REQ_OTP",
            "EXIT",
        ])

        self.assertIn("Invalid input symbol.", output)
        self.assertIn("Current state : idle", output)
        self.assertIn("Next state    : W0_T3", output)

        # Only REQ_OTP should have produced a machine execution result.
        self.assertEqual(
            output.count("MACHINE EXECUTION RESULT"),
            1
        )

    def test_cli_accepts_lowercase_inputs(self):
        """The CLI must accept lowercase input and normalize it."""

        output = self.run_cli_with_inputs([
            "req_otp",
            "EXIT",
        ])

        self.assertIn("Input symbol  : REQ_OTP", output)
        self.assertIn("Output symbol : SEND_SMS", output)
        self.assertIn("Next state    : W0_T3", output)


if __name__ == "__main__":
    unittest.main()
