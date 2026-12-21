# Hospital Management System for Odoo 20

Install
-------
1. Copy the `hospital_management` folder into your Odoo addons path.
2. Restart Odoo, enable developer mode, Apps > Update Apps List, then install "Hospital Management System".
   Command line: `odoo-bin -d YOUR_DB -i hospital_management`
3. Optional sample data: create the database with `--with-demo` (Odoo 20 does not load demo data by default).

Roles (Settings > Users > Hospital)
-----------------------------------
Staff, Receptionist, Doctor, Nurse, Lab Technician, Pharmacist, Billing Officer, Manager.
Link doctor/nurse profiles to their Odoo user (Hospital > Staff) so record-level access works.

Demo logins (password = login): doctor, nurse, reception, lab, pharmacist, billing. Admin sees everything.

Dependencies: base, mail only.
