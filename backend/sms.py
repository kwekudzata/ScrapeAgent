import logging
from typing import Optional
from twilio.rest import Client
from config import settings

logger = logging.getLogger(__name__)

def send_message(to_number: str, text: str, delivery_method: str = "sms") -> bool:
    """Send an SMS or WhatsApp message using Twilio."""
    
    if not all([settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN]):
        logger.warning("Twilio credentials not fully configured. Skipping message.")
        return False
        
    try:
        client = Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
        
        # Twilio standard limit is 1600 characters per message.
        if len(text) > 1500:
            text = text[:1490] + "\\n...[truncated]"
            
        if delivery_method.lower() == "whatsapp":
            from_number = settings.TWILIO_WHATSAPP_NUMBER
            if not from_number:
                logger.warning("TWILIO_WHATSAPP_NUMBER not set.")
                return False
                
            # Ensure proper prefix
            if not to_number.startswith("whatsapp:"):
                to_number = f"whatsapp:{to_number}"
        else:
            from_number = settings.TWILIO_PHONE_NUMBER
            if not from_number:
                logger.warning("TWILIO_PHONE_NUMBER not set.")
                return False

        message = client.messages.create(
            body=text,
            from_=from_number,
            to=to_number
        )
        
        logger.info(f"{delivery_method.upper()} sent successfully to {to_number}. SID: {message.sid}")
        return True
    except Exception as e:
        logger.error(f"Failed to send {delivery_method.upper()} to {to_number}: {str(e)}")
        return False
