# Contributing

Bug reports and pull requests are welcome. Please use synthetic transaction data in issues and pull requests; never include real card numbers, personal data, secrets, or database files.

## Development setup

1. Create and activate a Python virtual environment.
2. Install `requirements.txt`.
3. Run `uvicorn main:app --reload` and open `http://127.0.0.1:8000`.
4. Use the synthetic demo workflow when demonstrating the application.

For a change, describe the behavior being changed, the reason, and how you checked it. Keep rule thresholds configurable and describe any change to their meaning. Alerts must remain review signals, not claims of fraud.
