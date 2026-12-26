# Security

Please report a security problem privately: on GitHub open **Security > Report a vulnerability**. Don't open a public issue.

Good to know:

- The app downloads packages by name. A wrong or look-alike name can be someone else's package, so check the list.
- `install_check.py` spots files that changed by accident. It is not a signature: someone who can edit the USB stick
  can edit the manifest too.
