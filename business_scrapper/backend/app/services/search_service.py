from ..models import Business

async def search_leads(query: str, country_code: str, city: str) -> list:
    # Placeholder for actual search logic
    # Replace with your existing LeadPipelineOrchestrator logic
    return [
        Business(
            display_name="Example Business",
            website="https://example.com",
            primary_location={"country_code": country_code, "city": city},
            contacts=[{"type": "email", "value": "info@example.com"}],
        ).dict()
    ]