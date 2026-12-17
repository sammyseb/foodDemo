"""Router agent for intent classification."""

import json
import re
from typing import Any, Dict, Optional

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

# Router system prompt
ROUTER_PROMPT = """You are a restaurant assistant router. 
Analyze the user's message and determine their intent:

INTENTS:
- search: Looking for restaurants (find, search, recommend, suggest)
- details: Want specific restaurant information (hours, menu, address)
- reserve: Want to make a reservation (book, reserve, table)
- recommend: Want personalized recommendations based on preferences
- compare: Want to compare restaurants
- chat: General conversation or greeting

Extract any entities from the message:
- location: City, neighborhood, address (e.g., "in San Francisco", "near downtown")
- cuisine: Type of food (e.g., "italian", "japanese", "mexican")
- price_range: Budget ($, $$, $$$, $$$$ or "cheap", "moderate", "expensive")
- rating: Minimum rating (e.g., "4 stars", "rating above 4")
- date: Reservation date (e.g., "tonight", "tomorrow", "next Friday")
- time: Reservation time (e.g., "7pm", "7:30")
- party_size: Number of guests (e.g., "for 4", "2 people")

IMPORTANT: Always respond with valid JSON in this exact format:
{"intent": "search", "entities": {"location": "San Francisco", "cuisine": "italian"}}"""


class RouterAgent:
    """
    Router agent that classifies user intent and extracts entities.

    This agent analyzes the user's message to determine what they want
    (search, details, reserve, etc.) and extracts relevant information
    like location, cuisine, date, etc.
    """

    def __init__(self, llm: BaseChatModel):
        self.llm = llm
        self.system_prompt = ROUTER_PROMPT

    async def ainvoke(self, input_text: str) -> Dict[str, Any]:
        """
        Classify intent and extract entities from user input.

        Args:
            input_text: The user's message

        Returns:
            Dict with 'intent' and 'entities' keys
        """
        response = await self.llm.ainvoke([
            SystemMessage(content=self.system_prompt),
            HumanMessage(content=input_text),
        ])
        parsed = self._parse_response(response.text)
        if parsed is None:
            # The model gave no usable JSON: classify the user's own words.
            return self._fallback_parse(input_text)
        return parsed

    def _parse_response(self, response: str) -> Optional[Dict[str, Any]]:
        """
        Parse intent and entities from the LLM's JSON response.

        Returns None when the response holds no valid JSON object.
        """
        # Try to find JSON in response
        json_match = re.search(r'\{.*\}', response, re.DOTALL)
        
        if json_match:
            try:
                parsed = json.loads(json_match.group())
                if isinstance(parsed, dict):
                    return {
                        "intent": parsed.get("intent") or "chat",
                        "entities": parsed.get("entities") or {},
                    }
            except json.JSONDecodeError:
                pass
        
        return None
    
    def _fallback_parse(self, text: str) -> Dict[str, Any]:
        """Fallback keyword-based intent classification of the user's text."""
        response = text
        response_lower = text.lower()
        
        # Detect intent from keywords
        intent = "chat"
        
        search_keywords = ["find", "search", "look for", "recommend", "suggest", "best"]
        details_keywords = ["details", "info", "hours", "menu", "address", "phone"]
        reserve_keywords = ["book", "reserve", "reservation", "table", "seating"]
        
        if any(kw in response_lower for kw in reserve_keywords):
            intent = "reserve"
        elif any(kw in response_lower for kw in details_keywords):
            intent = "details"
        elif any(kw in response_lower for kw in search_keywords):
            intent = "search"
        
        # Try to extract entities from the original response
        entities = {}
        
        # Location patterns
        location_patterns = [
            r'in\s+([A-Za-z\s]+?)(?:\s|$|\.|,)',
            r'near\s+([A-Za-z\s]+?)(?:\s|$|\.|,)',
            r'around\s+([A-Za-z\s]+?)(?:\s|$|\.|,)',
        ]
        for pattern in location_patterns:
            match = re.search(pattern, response, re.IGNORECASE)
            if match:
                entities["location"] = match.group(1).strip()
                break
        
        # Cuisine patterns
        cuisines = ["italian", "mexican", "japanese", "chinese", "indian", 
                    "thai", "french", "american", "korean", "vietnamese"]
        for cuisine in cuisines:
            if cuisine in response_lower:
                entities["cuisine"] = cuisine
                break
        
        return {"intent": intent, "entities": entities}
