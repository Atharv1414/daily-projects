"""Helpdesk Ticketing API: IT service-desk tickets with business-hours SLA clocks.

FastAPI + SQLAlchemy 2.0. Tickets get an ITIL priority from impact x urgency, are routed to the
least-loaded agent in the owning team, and carry response and resolution SLA clocks that respect
opening hours, UK bank holidays and time spent waiting on the customer.
"""

__version__ = "1.0.0"
