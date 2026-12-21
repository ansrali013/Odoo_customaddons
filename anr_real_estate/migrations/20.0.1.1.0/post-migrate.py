"""Bring existing rent payments in line with the new status model.

* The 'overdue' status is now derived from the due date, so stored records are
  moved back to Pending or Partially Paid.
* Payments no longer need a payment date until money is received.
"""


def migrate(cr, version):
    cr.execute("""
        UPDATE real_estate_rent_payment
           SET state = CASE WHEN COALESCE(amount_paid, 0) > 0 THEN 'partial' ELSE 'draft' END
         WHERE state = 'overdue'
    """)
