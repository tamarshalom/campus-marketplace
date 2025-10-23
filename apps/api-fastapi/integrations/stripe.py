"""
Stripe integration for Campus Market payments.

This module provides functions to interact with Stripe's API for:
- Creating payment intents
- Processing payments
- Handling webhooks
- Managing customers
- Creating payment methods
"""

import stripe
import os
import httpx
from typing import Dict, Any, Optional
from decimal import Decimal
from pydantic import BaseModel, Field

# Initialize Stripe with secret key from environment
stripe.api_key = os.getenv("STRIPE_SECRET_KEY")

if not stripe.api_key:
    raise ValueError("STRIPE_SECRET_KEY environment variable is required")


class StripeIntegration:
    """Stripe integration class for payment processing."""
    
    def __init__(self):
        """Initialize Stripe integration."""
        self.stripe = stripe
        self.webhook_secret = os.getenv("STRIPE_WEBHOOK_SECRET")
        self.base_url = "http://payments-node:4001"
        self.api_token = os.getenv("API_INTERNAL_TOKEN")
        self.http_client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={"Authorization": f"Bearer {self.api_token}"} if self.api_token else {}
        )
    
    async def create_payment_intent(
        self,
        amount_cents: int,
        currency: str = "usd",
        customer_id: Optional[str] = None,
        metadata: Optional[Dict[str, str]] = None
    ) -> Dict[str, Any]:
        """
        Create a payment intent for processing a payment.
        
        Args:
            amount_cents: Amount in cents (e.g., 1000 for $10.00)
            currency: Currency code (default: "usd")
            customer_id: Stripe customer ID (optional)
            metadata: Additional metadata (optional)
            
        Returns:
            Payment intent object from Stripe
            
        Raises:
            stripe.error.StripeError: If payment intent creation fails
        """
        try:
            intent_data = {
                "amount": amount_cents,
                "currency": currency,
                "automatic_payment_methods": {
                    "enabled": True
                }
            }
            
            if customer_id:
                intent_data["customer"] = customer_id
                
            if metadata:
                intent_data["metadata"] = metadata
                
            payment_intent = self.stripe.PaymentIntent.create(**intent_data)
            
            return {
                "id": payment_intent.id,
                "client_secret": payment_intent.client_secret,
                "status": payment_intent.status,
                "amount": payment_intent.amount,
                "currency": payment_intent.currency
            }
            
        except stripe.error.StripeError as e:
            raise e
    
    async def create_customer(
        self,
        email: str,
        name: Optional[str] = None,
        metadata: Optional[Dict[str, str]] = None
    ) -> Dict[str, Any]:
        """
        Create a Stripe customer.
        
        Args:
            email: Customer email address
            name: Customer name (optional)
            metadata: Additional metadata (optional)
            
        Returns:
            Customer object from Stripe
            
        Raises:
            stripe.error.StripeError: If customer creation fails
        """
        try:
            customer_data = {"email": email}
            
            if name:
                customer_data["name"] = name
                
            if metadata:
                customer_data["metadata"] = metadata
                
            customer = self.stripe.Customer.create(**customer_data)
            
            return {
                "id": customer.id,
                "email": customer.email,
                "name": customer.name,
                "created": customer.created
            }
            
        except stripe.error.StripeError as e:
            raise e
    
    async def retrieve_payment_intent(self, payment_intent_id: str) -> Dict[str, Any]:
        """
        Retrieve a payment intent by ID.
        
        Args:
            payment_intent_id: Stripe payment intent ID
            
        Returns:
            Payment intent object from Stripe
            
        Raises:
            stripe.error.StripeError: If retrieval fails
        """
        try:
            payment_intent = self.stripe.PaymentIntent.retrieve(payment_intent_id)
            
            return {
                "id": payment_intent.id,
                "status": payment_intent.status,
                "amount": payment_intent.amount,
                "currency": payment_intent.currency,
                "client_secret": payment_intent.client_secret,
                "charges": payment_intent.charges.data if payment_intent.charges else []
            }
            
        except stripe.error.StripeError as e:
            raise e
    
    async def confirm_payment_intent(
        self,
        payment_intent_id: str,
        payment_method_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Confirm a payment intent.
        
        Args:
            payment_intent_id: Stripe payment intent ID
            payment_method_id: Payment method ID (optional)
            
        Returns:
            Confirmed payment intent object
            
        Raises:
            stripe.error.StripeError: If confirmation fails
        """
        try:
            confirm_data = {}
            if payment_method_id:
                confirm_data["payment_method"] = payment_method_id
                
            payment_intent = self.stripe.PaymentIntent.confirm(
                payment_intent_id,
                **confirm_data
            )
            
            return {
                "id": payment_intent.id,
                "status": payment_intent.status,
                "amount": payment_intent.amount,
                "currency": payment_intent.currency
            }
            
        except stripe.error.StripeError as e:
            raise e
    
    async def create_connect_onboarding_link(self, user_id: str) -> str:
        """
        Create a Stripe Connect onboarding link for a user.
        
        Args:
            user_id: User ID for the onboarding link
            
        Returns:
            Onboarding URL from the payments service
            
        Raises:
            httpx.HTTPError: If the request fails
        """
        try:
            response = await self.http_client.post(
                "/connect/create-account",
                json={"user_id": user_id}
            )
            response.raise_for_status()
            
            data = response.json()
            return data["accountLink"]["url"]
            
        except httpx.HTTPError as e:
            raise e
    
    async def create_payment_intent(
        self, 
        listing_id: str, 
        buyer_id: str, 
        amount_cents: int, 
        seller_connect_id: str
    ) -> str:
        """
        Create a payment intent for a listing purchase.
        
        Args:
            listing_id: ID of the listing being purchased
            buyer_id: ID of the buyer
            amount_cents: Amount in cents
            seller_connect_id: Stripe Connect account ID of the seller
            
        Returns:
            Client secret for payment confirmation
            
        Raises:
            httpx.HTTPError: If the request fails
        """
        try:
            response = await self.http_client.post(
                "/payments/create-intent",
                json={
                    "listing_id": listing_id,
                    "buyer_id": buyer_id,
                    "amount_cents": amount_cents,
                    "seller_connect_id": seller_connect_id
                }
            )
            response.raise_for_status()
            
            data = response.json()
            return data["clientSecret"]
            
        except httpx.HTTPError as e:
            raise e
    
    def verify_webhook_signature(self, payload: bytes, signature: str) -> bool:
        """
        Verify Stripe webhook signature.
        
        Args:
            payload: Raw webhook payload
            signature: Stripe signature header
            
        Returns:
            True if signature is valid, False otherwise
        """
        try:
            if not self.webhook_secret:
                return False
                
            self.stripe.Webhook.construct_event(
                payload, signature, self.webhook_secret
            )
            return True
            
        except stripe.error.SignatureVerificationError:
            return False
        except Exception:
            return False


# Create global instance
stripe_integration = StripeIntegration()
