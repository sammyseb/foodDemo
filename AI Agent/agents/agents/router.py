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
- search: Looking for restaurants or places to eat (find, search, recommend, suggest, "X food in Y")
- details: Want specific restaurant information (hours, menu, address)
- reserve: Want to make a reservation (book, reserve, table)
- recommend: Want personalized recommendations based on preferences
- compare: Want to compare restaurants
- chat: General conversation, greetings, thanks, and questions about food
  itself rather than where to eat it (e.g. "what is ramen?", recipes, nutrition)

Extract any entities from the message:
- location: The most specific place the user gave, keeping the neighborhood
  or landmark together with its city (e.g., "Mission District, San Francisco",
  "Capitol Hill, Seattle", "Pike Place Market"). Never shorten it to just the city.
- cuisine: Type of food (e.g., "italian", "japanese", "mexican")
- price_range: Budget ($, $$, $$$, $$$$ or "cheap", "moderate", "expensive")
- rating: Minimum rating (e.g., "4 stars", "rating above 4")
- date: Reservation date (e.g., "tonight", "tomorrow", "next Friday")
- time: Reservation time (e.g., "7pm", "7:30")
- party_size: Number of guests (e.g., "for 4", "2 people")

IMPORTANT: Always respond with valid JSON in this exact format:
{"intent": "search", "entities": {"location": "San Francisco", "cuisine": "italian"}}"""


# Words that mean the user wants restaurants found, even without "find".
SEARCH_KEYWORDS = [
    "find", "search", "look for", "recommend", "suggest", "best",
    "restaurant", "resturant", "restaraunt", "food", "eat", "dinner", "lunch",
    "breakfast", "brunch", "cafe", "café", "cuisine", "places to",
]


def mentions_restaurant_search(text: str) -> bool:
    """True if the text asks about restaurants, food or eating out."""
    lowered = text.lower()
    return any(kw in lowered for kw in SEARCH_KEYWORDS)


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
        if parsed["intent"] == "chat" and mentions_restaurant_search(input_text):
            # Only the search path can look restaurants up; the chat path
            # would answer from the model's memory.
            fallback = self._fallback_parse(input_text)
            parsed = {
                "intent": "search",
                "entities": {**fallback["entities"], **parsed["entities"]},
            }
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
        
        search_keywords = SEARCH_KEYWORDS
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
        
        # Location: the words after "in", "near" or "around", up to punctuation
        # or a word that starts a new phrase ("in San Francisco for 2" -> "San Francisco"),
        # keeping a following ", City" ("in Capitol Hill, Seattle").
        location_match = re.search(
            # A place, optionally followed by ", City" ("Mission District, San Francisco").
            r"\b(?:in|near|around)\s+([A-Za-z][A-Za-z .'-]*?(?:,\s*(?-i:[A-Z])[A-Za-z .'-]*?)?)"
            r"(?=\s*(?:[?!,;]|\.$|$|\b(?:for|with|that|tonight|today|tomorrow|please)\b))",
            response,
            re.IGNORECASE,
        )
        if location_match:
            location = location_match.group(1).strip(" .")
            if location.lower() not in {"me", "here", "my area", "the area"}:
                entities["location"] = location

        # Cuisine patterns
        cuisines = ["italian", "mexican", "japanese", "chinese", "indian", 
                    "thai", "french", "american", "korean", "vietnamese"]
        for cuisine in cuisines:
            if cuisine in response_lower:
                entities["cuisine"] = cuisine
                break

        # Naming a cuisine and a place ("thai in Boston") is a search too.
        if intent == "chat" and entities.get("cuisine") and entities.get("location"):
            intent = "search"
        
        return {"intent": intent, "entities": entities}
