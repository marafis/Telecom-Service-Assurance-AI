
from dotenv import load_dotenv

from google.adk.apps import App
from google.adk.runners import InMemoryRunner

from app.agent.agent import root_agent


# Load Google Cloud configuration.
load_dotenv()

# Wrap the root agent in an ADK application.
app = App(
    name="telecom_service_assurance",
    root_agent=root_agent,
)

# Create a local runner.
runner = InMemoryRunner(app=app)
