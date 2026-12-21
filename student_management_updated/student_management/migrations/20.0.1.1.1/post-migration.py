def migrate(cr, version):
    """Existing marksheets: a subject counts as entered when its marksheet already has marks.
    Marksheets with every mark at 0 become Pending until marks are entered."""
    cr.execute("""
        UPDATE student_marksheet_line l
           SET marks_entered = TRUE
         WHERE EXISTS (SELECT 1 FROM student_marksheet_line o
                        WHERE o.marksheet_id = l.marksheet_id AND o.marks_obtained > 0)
    """)
    cr.execute("""
        UPDATE student_marksheet m
           SET result = 'pending'
         WHERE NOT EXISTS (SELECT 1 FROM student_marksheet_line l
                            WHERE l.marksheet_id = m.id AND l.marks_entered)
    """)
