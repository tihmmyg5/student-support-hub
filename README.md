# Student Support Hub

A safe web application for the Student Support Service at Leeds Trinity. Students can submit requests for assistance; advisers handle these requests; a service manager supervises the operation. Developed for COM7033 Secure Software Development.

## Run it

    conda activate msc-coursework
    pip install -r requirements.txt
    python app.py            # open https://127.0.0.1:5001
    python -m pytest -v      # run the automated tests

## Security approach

Built with the Secure Software Development Life Cycle (SSDLC) and Zero Trust
("never trust, always verify"). Requirements, threat model and test evidence
are in the docs/ folder.