import json
import logging
import os
import requests
import base64
from dialog_utils import (
    get_slot_values,
    set_slot,
    invoke_bedrock,
    extract_tag_content,
)

# Logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Constants
MODEL_ID = os.environ.get("foundation_model", "us.amazon.nova-micro-v1:0")
PC_API_ROOT = os.environ.get('PC_API_ROOT')
CC_API_ROOT = os.environ.get('CC_API_ROOT')

def lambda_handler(event, context):
    logger.info(f"Claim fulfillment event: {json.dumps(event, default=str)}")
    logger.info("Lambda handler started")
    logger.info(f"Event: {json.dumps(event, default=str)}")
    logger.info(f"Context: {context}")
    logger.info(f"Environment variables: CC_API_ROOT={CC_API_ROOT}, PC_API_ROOT={PC_API_ROOT}")    
    
    try:
        # Extract session information
        session_state = event["sessionState"]
        intent = session_state["intent"]
        slots = intent["slots"]
        session_attributes = session_state.get("sessionAttributes", {})
        invocation_source = event.get("invocationSource")
        
        # Bot information
        bot_id = event["bot"]["id"]
        bot_version = event["bot"]["version"]
        locale_id = event["bot"]["localeId"]
        
        if invocation_source == "DialogCodeHook":
            return handle_dialog_code_hook(event, bot_id, bot_version, locale_id, intent, slots, session_attributes)
        elif invocation_source == "FulfillmentCodeHook":
            return handle_fulfillment(event, intent, slots, session_attributes)
        
    except Exception as e:
        logger.error(f"Error in claim fulfillment: {str(e)}", exc_info=True)
        return {
            "sessionState": {
                "dialogAction": {"type": "Close"},
                "intent": {"name": intent["name"], "state": "Failed"},
                "sessionAttributes": session_attributes,
            },
            "messages": [
                {
                    "contentType": "PlainText",
                    "content": "I'm sorry, there was an error processing your claim. Please try again later.",
                }
            ],
        }

def handle_dialog_code_hook(event, bot_id, bot_version, locale_id, intent, slots, session_attributes):
    """Handle slot validation during dialog"""
    
    input_transcript = event.get("inputTranscript", "")
    proposed_next_state = event.get("proposedNextState", {})
    intent_name = intent["name"]
    
    # Skip processing if input is empty (Lex retry)
    if not input_transcript.strip():
        return {
            "sessionState": {
                "dialogAction": {"type": "Delegate"},
                "intent": {"name": intent_name, "slots": slots, "state": "InProgress"},
                "sessionAttributes": session_attributes,
            }
        }
    
    # Handle ConfirmAccountNumber intent
    if intent_name == "ConfirmAccountNumber":
        return handle_confirm_account_number(event, intent, slots, session_attributes, input_transcript, proposed_next_state)
    
    # Handle claim-related intents
    if intent_name in ["CreateClaim", "ClaimIntent", "ClaimCollection"]:
        # Auto-fill LossCause if WhatHappened is filled but LossCause is empty
        what_happened = get_slot_value(slots, "WhatHappened")
        loss_cause = get_slot_value(slots, "LossCause")
        
        if what_happened and not loss_cause:
            derived_loss_cause = validate_loss_cause(what_happened)
            if derived_loss_cause:  # Only set if we found a match
                slots = set_slot(slots, "LossCause", what_happened, derived_loss_cause)
                logger.info(f"Auto-filled LossCause '{derived_loss_cause}' from description: {what_happened}")
    
    # Only intervene if Lex is explicitly asking to elicit a slot (slot miss)
    dialog_action = proposed_next_state.get("dialogAction", {})
    if dialog_action.get("type") == "ElicitSlot":
        current_slot = dialog_action.get("slotToElicit")
        
        # Handle ClaimDate slot misses with direct validation
        if current_slot == "ClaimDate":
            # Only validate if slot is empty AND the transcription shows ClaimDate was resolved
            current_slot_value = get_slot_value(slots, current_slot)
            transcriptions = event.get("transcriptions", [])
            
            # Check if any transcription resolved ClaimDate slot
            claim_date_in_transcript = False
            for transcription in transcriptions:
                resolved_slots = transcription.get("resolvedSlots", {})
                if "ClaimDate" in resolved_slots:
                    claim_date_in_transcript = True
                    break
            
            if not current_slot_value and claim_date_in_transcript:
                validated_slot = validate_slot_direct(current_slot, input_transcript)
                
                if validated_slot:
                    slots = set_slot(slots, current_slot, input_transcript, validated_slot)
                    
                    return {
                        "sessionState": {
                            "dialogAction": {"type": "Delegate"},
                            "intent": {
                                "name": intent["name"],
                                "slots": slots,
                                "state": "InProgress",
                            },
                            "sessionAttributes": session_attributes,
                        }
                    }
    
    # Default: delegate to Lex
    return {
        "sessionState": {
            "dialogAction": {"type": "Delegate"},
            "intent": {"name": intent_name, "slots": slots, "state": "InProgress"},
            "sessionAttributes": session_attributes,
        }
    }

def handle_confirm_account_number(event, intent, slots, session_attributes, input_transcript, proposed_next_state):
    """Handle ConfirmAccountNumber intent with DOB and address verification"""
    
    dialog_action = proposed_next_state.get("dialogAction", {})
    invocation_label = event.get("invocationLabel", "")
    
    # Only process if this is the ConfirmDOBAddressSlot code hook (invocationLabel = "Check")
    # Skip if this is being called for ConfirmAccountNumberSlot
    if invocation_label != "Check":
        return {
            "sessionState": {
                "dialogAction": {"type": "Delegate"},
                "intent": {"name": intent["name"], "slots": slots, "state": "InProgress"},
                "sessionAttributes": session_attributes,
            }
        }
    
    # Check if we have input for ConfirmDOBAddressSlot
    confirm_slot_value = get_slot_value(slots, "ConfirmDOBAddressSlot")
    
    # Validate the ConfirmDOBAddressSlot input
    if input_transcript and confirm_slot_value:
        # Get DOB and full address from session attributes with fallback test values
        dob = session_attributes.get("dob") or session_attributes.get("vdob") or "1985-10-06"
        full_address = session_attributes.get("fullAddress") or "123 Main St, San Mateo, CA, 94404"
        
        # Use Bedrock to verify the user's utterance against DOB and address
        verification_result = verify_dob_address_with_bedrock(input_transcript, dob, full_address)
        
        if verification_result:
            # Verification successful - set the slot and fulfill the intent
            slots = set_slot(slots, "ConfirmDOBAddressSlot", input_transcript, "verified")
            return {
                "sessionState": {
                    "dialogAction": {"type": "ElicitIntent"},
                    "intent": {"name": intent["name"], "slots": slots, "state": "Fulfilled"},
                    "sessionAttributes": session_attributes,
                },
                "messages": [
                    {
                        "contentType": "PlainText",
                        "content": "Thank you for verifying your identity. How can we help you today?",
                    }
                ],
            }
        else:
            # Verification failed - clear the slot and reprompt
            slots["ConfirmDOBAddressSlot"] = None
            return {
                "sessionState": {
                    "dialogAction": {
                        "type": "ElicitSlot",
                        "slotToElicit": "ConfirmDOBAddressSlot"
                    },
                    "intent": {"name": intent["name"], "slots": slots, "state": "InProgress"},
                    "sessionAttributes": session_attributes,
                },
                "messages": [
                    {
                        "contentType": "PlainText",
                        "content": "I'm sorry I didn't get that can you please try that again",
                    }
                ],
            }
    
    # Default: delegate to Lex
    return {
        "sessionState": {
            "dialogAction": {"type": "Delegate"},
            "intent": {"name": intent["name"], "slots": slots, "state": "InProgress"},
            "sessionAttributes": session_attributes,
        }
    }

def verify_dob_address_with_bedrock(user_utterance, expected_dob, expected_address):
    """Use Bedrock to verify if user utterance contains matching DOB and address information"""
    
    verification_prompt = f"""
    You are verifying a customer's identity by checking if their spoken response contains information that matches their date of birth and address on file.
    
    Expected Date of Birth: {expected_dob}
    Expected Address: {expected_address}
    
    Customer's Response: "{user_utterance}"
    
    STRICT REQUIREMENTS:
    1. The response MUST contain recognizable date information (month, day, year or variations)
    2. The response MUST contain recognizable address information (street number, street name, or city)
    3. Both DOB and address elements must be present - missing either one means FAILED
    
    Be lenient ONLY with:
    - Different date formats (10/6/1985, October 6 1985, etc.)
    - Minor transcription errors in street names ("Main" vs "Maine")
    - Abbreviated or partial addresses (just street and city is OK)
    
    DO NOT accept:
    - Random numbers that don't match the date pattern
    - Words that sound nothing like the address
    - Responses missing clear date OR address information
    
    Return "VERIFIED" only if you can clearly identify BOTH date and address information that reasonably matches the expected values.
    Return "FAILED" if either DOB or address is missing or clearly wrong.
    
    <verification_result>
    [VERIFIED or FAILED]
    </verification_result>
    """
    
    try:
        logger.info(f"Incoming prompt: {verification_prompt}")
        response = invoke_bedrock(verification_prompt, MODEL_ID)
        logger.info(f"LLM response: {response}")
        result = extract_tag_content(response, "verification_result")
        logger.info(f"Verification result: {result}")
        return result == "VERIFIED"
    except Exception as e:
        logger.error(f"Error verifying DOB and address: {str(e)}")
        return False

def looks_like_date(utterance):
    """Check if utterance looks like a date input"""
    utterance_lower = utterance.lower().strip()
    
    # Date keywords
    date_words = ['yesterday', 'today', 'tomorrow', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday',
                  'january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december',
                  'last', 'this', 'next', 'week', 'month', 'year', 'ago']
    
    # Check for date patterns (numbers with slashes, dashes, etc.)
    import re
    date_patterns = [r'\d{1,2}[/-]\d{1,2}[/-]\d{2,4}', r'\d{1,2}[/-]\d{1,2}', r'\d{4}-\d{2}-\d{2}']
    
    # If it contains date words or matches date patterns, it's likely a date
    if any(word in utterance_lower for word in date_words):
        return True
    
    for pattern in date_patterns:
        if re.search(pattern, utterance):
            return True
    
    # If it's a short utterance (likely not a claim description), could be a date
    if len(utterance.split()) <= 3:
        return True
        
    return False

def validate_slot_with_bedrock(bot_id, bot_version, locale_id, intent_name, slot_name, utterance):
    """Use Bedrock to validate and correct slot values"""
    
    # Get predefined slot values for validation
    slot_values = get_slot_values(bot_id, bot_version, locale_id, intent_name, slot_name)
    
    if not slot_values:
        logger.info(f"No predefined values for slot {slot_name}, using direct validation")
        return validate_slot_direct(slot_name, utterance)
    
    # Use slot assistance prompt for predefined slots
    try:
        with open("slot_assistance_prompt.txt", "r", encoding="utf-8") as file:
            slot_assistance_prompt = file.read()
        
        llm_output = invoke_bedrock(
            slot_assistance_prompt.format(
                slot_values=slot_values, 
                utterance=utterance
            ),
            MODEL_ID,
        )
        
        llm_mapped_slot = extract_tag_content(llm_output, "slot_output")
        llm_confidence = extract_tag_content(llm_output, "confidence_score")
        
        if llm_mapped_slot and llm_mapped_slot.upper() != "NOT SURE" and float(llm_confidence) >= 0.7:
            return llm_mapped_slot
            
    except Exception as e:
        logger.error(f"Error validating slot with Bedrock: {str(e)}")
    
    return None

def validate_slot_direct(slot_name, utterance):
    """Direct validation for slots without predefined values"""
    
    if slot_name == "ClaimDate":
        return validate_date(utterance)
    elif slot_name == "WhatHappened":
        return validate_description(utterance)
    elif slot_name == "LossCause":
        return validate_loss_cause(utterance)
    
    return utterance

def validate_date(utterance):
    """Validate and normalize date input"""
    date_validation_prompt = f"""
    Analyze this utterance and extract a valid date: "{utterance}"
    
    Return the date in YYYY-MM-DD format if you can identify one.
    If no clear date is found, return "INVALID".
    
    Examples:
    - "yesterday" -> calculate based on today
    - "last week" -> calculate approximate date
    - "January 15th" -> assume current year
    - "01/15/2024" -> 2024-01-15
    
    <date_output>
    [YYYY-MM-DD format or INVALID]
    </date_output>
    """
    
    try:
        response = invoke_bedrock(date_validation_prompt, MODEL_ID)
        date_result = extract_tag_content(response, "date_output")
        return date_result if date_result != "INVALID" else None
    except:
        return None

def validate_description(utterance):
    """Validate claim description"""
    if len(utterance.strip()) >= 10:  # Minimum description length
        return utterance.strip()
    return None

def validate_loss_cause(utterance):
    """Map description to standard loss cause using simple keyword matching"""
    utterance_lower = utterance.lower()
    
    # Simple keyword mapping - only return value if there's a match
    if any(word in utterance_lower for word in ['fire', 'burn', 'flame', 'smoke']):
        return 'fire'
    elif any(word in utterance_lower for word in ['water', 'flood', 'leak', 'pipe', 'rain']):
        return 'water'
    elif any(word in utterance_lower for word in ['wind', 'storm', 'hurricane', 'tornado']):
        return 'wind'
    elif any(word in utterance_lower for word in ['hail', 'hailstorm']):
        return 'hail'
    elif any(word in utterance_lower for word in ['theft', 'steal', 'stolen', 'burglar', 'rob']):
        return 'theft'
    elif any(word in utterance_lower for word in ['vandal', 'damage', 'broke', 'smash']):
        return 'vandalism'
    elif any(word in utterance_lower for word in ['collision', 'crash', 'hit', 'accident', 'car']):
        return 'collision'
    else:
        return None  # No match found, let Lex ask the user

def handle_fulfillment(event, intent, slots, session_attributes):
    """Handle fulfillment for different intents"""
    
    intent_name = intent["name"]
    
    if intent_name == "ConfirmAccountNumber":
        return {
            "sessionState": {
                "dialogAction": {"type": "ElicitIntent"},
                "intent": {"name": intent_name, "state": "Fulfilled"},
                "sessionAttributes": session_attributes,
            },
            "messages": [
                {
                    "contentType": "PlainText",
                    "content": "Thank you for verifying your identity. How can we help you today?",
                }
            ],
        }
    
    # Handle claim creation intents
    logger.info("Starting claim fulfillment")
    
    # Extract slot values
    what_happened = get_slot_value(slots, "WhatHappened")
    claim_date = get_slot_value(slots, "ClaimDate")
    loss_cause = get_slot_value(slots, "LossCause")
    fault_rating = get_slot_value(slots, "FaultRating")
    
    # If LossCause is empty, derive it from WhatHappened
    if not loss_cause and what_happened:
        loss_cause = validate_loss_cause(what_happened)
        logger.info(f"Derived loss cause '{loss_cause}' from description: {what_happened}")
    
    # Get policy information from session attributes (with test defaults)
    policy_number = session_attributes.get("policyNumber", "pc:S-qIsWPQPcbpI-OmyPohs:9378978219")
    primary_insured_id = session_attributes.get("primaryInsuredId", "pc:S-qIsWPQPcbpI-OmyPohs")
    
    # Fixed JSON string - single line
    default_location = '{"addressLine1": "123 Main St", "city": "San Francisco", "state": {"code": "CA"}, "postalCode": "94102"}'
    primary_location = json.loads(session_attributes.get("primaryLocation", default_location))
    
    if not policy_number:
        return {
            "sessionState": {
                "dialogAction": {"type": "Close"},
                "intent": {"name": intent["name"], "state": "Failed"},
                "sessionAttributes": session_attributes,
            },
            "messages": [
                {
                    "contentType": "PlainText",
                    "content": "I'm sorry, I couldn't find your policy information. Please contact customer service.",
                }
            ],
        }
    
    # Always use nofault as default
    fault_rating = "nofault"
    logger.info(f"Using default fault rating: {fault_rating}")
    # Create the claim
    claim_result = create_claim(
        policy_number=policy_number,
        primary_insured_id=primary_insured_id,
        primary_location=primary_location,
        description=what_happened,
        loss_date=claim_date,
        loss_cause=loss_cause,
        fault_rating=fault_rating
    )
    
    if claim_result.get("success"):
        claim_number = claim_result.get("claim_number", "Unknown")
        customer_first_name = session_attributes.get("customerFirstName", "")
        
        message = f"Thank you for the details{', ' + customer_first_name if customer_first_name else ''}. I've initiated a claim for you. For your record, the claim number is {claim_number}. I will email this information to you as well.\n- A claims representative will contact you within the next 24 hours to gather more information.\n- Is there anything else I can assist you with in the meantime?"
        
        return {
            "sessionState": {
                "dialogAction": {"type": "ElicitIntent"},
                "intent": {"name": intent["name"], "state": "Fulfilled"},
                "sessionAttributes": session_attributes,
            },
            "messages": [
                {
                    "contentType": "PlainText",
                    "content": message,
                }
            ],
        }
    else:
        return {
            "sessionState": {
                "dialogAction": {"type": "Close"},
                "intent": {"name": intent["name"], "state": "Failed"},
                "sessionAttributes": session_attributes,
            },
            "messages": [
                {
                    "contentType": "PlainText",
                    "content": "I'm sorry, there was an error creating your claim. Please contact customer service for assistance.",
                }
            ],
        }

def determine_fault_rating_with_bedrock(description, loss_cause):
    """Use Bedrock to determine fault rating based on description and loss cause"""
    
    fault_rating_prompt = f"""
    Based on this claim information, determine the appropriate fault rating:
    
    What Happened: {description}
    Loss Cause: {loss_cause}
    
    Fault rating options (MUST use exact values):
    - nofault: Natural disasters, weather events, acts of nature, no customer fault
    - 1: Customer negligence, intentional acts, customer responsibility  
    - 0: Unclear circumstances requiring investigation
    
    <fault_rating_output>
    [nofault, 1, or 0]
    </fault_rating_output>
    """
    
    try:
        logger.info(f"Incoming prompt: {fault_rating_prompt}")
        response = invoke_bedrock(fault_rating_prompt, MODEL_ID)
        logger.info(f"LLM response: {response}")
        fault_rating = extract_tag_content(response, "fault_rating_output")
        logger.info(f"Extracted fault rating: {fault_rating}")
        
        # Clean up the fault rating (remove brackets if present)
        if fault_rating:
            fault_rating = fault_rating.strip("[]")
        
        # Map old values to new valid values
        if fault_rating == "atfault":
            fault_rating = "1"
        elif fault_rating == "unknown":
            fault_rating = "0"
        
        return fault_rating if fault_rating in ["nofault", "1", "0"] else "0"
    except Exception as e:
        logger.error(f"Error determining fault rating: {str(e)}")
        return "0"

def create_claim(policy_number, primary_insured_id, primary_location, description, loss_date, loss_cause, fault_rating):
    """Create claim using ClaimCenter API"""
    
    url = f"{CC_API_ROOT}/composite/v1/composite"
    
    # Get credentials from Secrets Manager
    credentials = get_guidewire_credentials()
    auth_string = f"{credentials['username']}:{credentials['password']}"
    credentials_b64 = base64.b64encode(auth_string.encode()).decode('ascii')
    headers = {
        'Authorization': f'Basic {credentials_b64}',
        'Content-Type': 'application/json'
    }
    
    # Build claim payload with correct ClaimCenter API structure
    claim_payload = {
        "requests": [
            {
                "method": "post",
                "uri": "/claim/v1/claims",
                "body": {
                    "data": {
                        "attributes": {
                            "description": description,
                            "lossDate": loss_date,
                            "policyNumber": policy_number,
                            "reportedByType": {"code": "self"},
                            "reporter": {"policySystemId": primary_insured_id},
                            "lossCause": {"code": loss_cause},
                            "faultRating": {"code": fault_rating},
                            "lossLocation": {
                                "addressLine1": primary_location.get("addressLine1", ""),
                                "city": primary_location.get("city", ""),
                                "state": {"code": primary_location.get("state", {}).get("code", "")},
                                "postalCode": primary_location.get("postalCode", "")
                            }
                        }
                    }
                },
                "vars": [
                    {
                        "name": "claimId",
                        "path": "$.data.attributes.id"
                    }
                ]
            },
            {
                "method": "post",
                "uri": "/claim/v1/claims/${claimId}/submit"
            }
        ]
    }
    
    try:
        logger.info(f"Creating claim with payload: {json.dumps(claim_payload, default=str)}")
        logger.info(f"Making API call to: {url}")
        
        # nosemgrep: use-raise-for-status
        response = requests.post(url, headers=headers, json=claim_payload, timeout=30)
        logger.info(f"API response status: {response.status_code}")
        logger.info(f"API response headers: {dict(response.headers)}")
        
        response.raise_for_status()
        
        result = response.json()
        logger.info(f"Claim creation response: {json.dumps(result, default=str)}")
        
        # Extract claim number from response - use the last response (submitted claim)
        claim_number = None
        if result.get("responses") and len(result["responses"]) > 0:
            # Use the last response which contains the submitted claim
            last_response = result["responses"][-1]
            if last_response.get("body", {}).get("data", {}).get("attributes"):
                claim_number = last_response["body"]["data"]["attributes"].get("claimNumber")
        
        logger.info(f"Extracted claim number: {claim_number}")
        
        return {
            "success": True,
            "claim_number": claim_number,
            "response": result
        }
        
    except requests.exceptions.RequestException as e:
        logger.error(f"HTTP error creating claim: {str(e)}")
        if hasattr(e, 'response') and e.response is not None:
            logger.error(f"Response status: {e.response.status_code}")
            logger.error(f"Response text: {e.response.text}")
        return {
            "success": False,
            "error": str(e)
        }
    except Exception as e:
        logger.error(f"Unexpected error creating claim: {str(e)}", exc_info=True)
        return {
            "success": False,
            "error": str(e)
        }

def get_slot_value(slots, slot_name):
    """Extract slot value from Lex slots structure"""
    slot = slots.get(slot_name)
    if slot and slot.get("value"):
        return slot["value"].get("interpretedValue") or slot["value"].get("originalValue")
    return None

def get_guidewire_credentials():
    """Retrieve credentials from AWS Secrets Manager"""
    import boto3
    import json
    
    secret_arn = os.environ.get('GUIDEWIRE_SECRET_ARN')
    if not secret_arn:
        raise ValueError("GUIDEWIRE_SECRET_ARN environment variable required")
    
    session = boto3.session.Session()
    client = session.client('secretsmanager')
    
    try:
        response = client.get_secret_value(SecretId=secret_arn)
        secret = json.loads(response['SecretString'])
        return {
            'username': secret['username'],
            'password': secret['password']
        }
    except Exception as e:
        logger.warning(f"Failed to retrieve credentials from Secrets Manager: {e}")
        raise