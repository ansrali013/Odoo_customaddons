"""Book stock is now derived from the issues: recompute the stored counters."""


def migrate(cr, version):
    cr.execute("""
        UPDATE library_book AS book
           SET issued_copies = COALESCE(loans.cnt, 0),
               available_copies = book.total_copies - COALESCE(loans.cnt, 0)
          FROM (
                SELECT b.id AS book_id,
                       (SELECT COUNT(*)
                          FROM library_issue i
                         WHERE i.book_id = b.id
                           AND i.state = 'issued') AS cnt
                  FROM library_book b
               ) AS loans
         WHERE loans.book_id = book.id
    """)
