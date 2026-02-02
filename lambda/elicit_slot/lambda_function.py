import boto3
import botocore
import json
import os
import base64
import gzip
import io
import logging

logger = logging.getLogger()
logger.setLevel(logging.INFO)

lexClient = boto3.client('lexv2-runtime')

def lambda_handler(event, context):

    logger.info('Event info {} '.format(json.dumps(event)))
    logger.info('boto3 version = {}'.format(boto3.__version__))
    logger.info('botocore version = {}'.format(botocore.__version__))

    session_id = event['Details']['ContactData']['ContactId']

    
    bot_id = os.getenv('BOT_ID')
    bot_alias_id = os.getenv('BOT_ALIAS_ID')
    
    
    intent = event['Details']['Parameters']['intentName']
    slot_to_elicit = event['Details']['Parameters']['slotToElicit']
    

    if bot_id is None or bot_alias_id is None:
        logger.error('ERROR: BOT_ID or BOT_ALIAS_ID not configured in settings')
        return 'ERROR: BOT_ID or BOT_ALIAS_ID not configured in settings'

    logger.debug('Calling put_session on BOT_ID {}/{}'.format(bot_id, bot_alias_id))

    bot_response = lexClient.put_session(
        botId=bot_id,
        botAliasId=bot_alias_id,
        localeId='en_US',
        sessionId=session_id,
        sessionState={
            'dialogAction': {
                'type': 'ElicitSlot',
                'slotToElicit': slot_to_elicit
            },            
            'intent': {
                'name': intent,
                'slots': {},
                'state': 'InProgress',
                'confirmationState': 'None'
            },
        
            'sessionAttributes': {}
        },
        requestAttributes={},
        responseContentType='text/plain; charset=utf-8'
    )
    
    logger.debug('response = {}'.format(json.dumps(bot_response, default=str)))

    if bot_response.get('sessionState'):
        session_state = decode_data(bot_response['sessionState'])
        logger.debug('sessionState = {}'.format(json.dumps(session_state, default=str)))
        
    response_string = "None"
    if bot_response.get('messages'):
        messages = decode_data(bot_response['messages'])
        response_string = messages[0]['content']
        logger.debug('response_message = {}'.format(response_string))
        
    
    
    response = {
        "result": response_string
        }
    
    return response


def decode_data(encoded_str):
    data = base64.b64decode(encoded_str)
    striodata = io.BytesIO(data)
    with gzip.GzipFile(fileobj=striodata, mode='r') as f:
        data = json.loads(f.read())
    return data
