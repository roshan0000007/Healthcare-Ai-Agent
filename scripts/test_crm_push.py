"""
Push 2 test bookings to Spark CRM through the same code path the call flow uses.

Usage:  python scripts/test_crm_push.py
"""

import logging
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(ROOT, '.env'))

logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')

from src.services.booking_state_manager import BookingState, BookingStateManager  # noqa: E402
from src.services.crm_booking_exporter import CRMBookingExporter  # noqa: E402

stamp = time.strftime('%Y%m%d%H%M%S')

TEST_BOOKINGS = [
    dict(
        booking_ref=f'BK-TEST-{stamp}-1',
        caller_number='+919876503211',
        patient_name='Rahul Verma',
        patient_email=f'rahul.verma.crmtest.{stamp}@example.com',
        selected_service_name='Full Body Checkup',
        selected_service_price=2500.0,
        preferred_date='2026-12-24',
        preferred_time='10:30',
        collection_mode='home',
        collection_address='Sector 15, Faridabad, Haryana',
    ),
    dict(
        booking_ref=f'BK-TEST-{stamp}-2',
        caller_number='09876503212',
        patient_name='Priya Singh',
        patient_email=None,  # email usually not collected on calls
        selected_service_name='Thyroid Profile',
        selected_service_price=799.0,
        preferred_date='2026-12-26',
        preferred_time='09:00',
        collection_mode='center',
        collection_address=None,
    ),
]


def make_manager(data):
    state = BookingState(call_id=f"test-call-{data['booking_ref']}", tenant_id=1,
                         caller_number=data['caller_number'])
    for key, value in data.items():
        if key != 'caller_number':
            setattr(state, key, value)
    return BookingStateManager(state)


def main():
    exporter = CRMBookingExporter()
    results = []
    for data in TEST_BOOKINGS:
        manager = make_manager(data)
        booking = CRMBookingExporter.booking_from_manager({'booking_ref': data['booking_ref']}, manager)
        print('\nPayload:', exporter.build_payload(booking))
        results.append((data['booking_ref'], exporter.push_booking(booking)))

    print('\n===== RESULTS =====')
    for ref, ok in results:
        print(f"{ref}: {'PUSHED' if ok else 'FAILED'}")
    sys.exit(0 if all(ok for _, ok in results) else 1)


if __name__ == '__main__':
    main()
