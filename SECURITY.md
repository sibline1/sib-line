# Security policy

Sib Line v0.1 is experimental research software. Do not use it to store, transfer, or secure real value.

## Reporting

Do not publish exploitable vulnerabilities before maintainers have had a reasonable opportunity to investigate. Open a private security advisory through GitHub's Security tab when available.

## Key safety

The prototype wallet writes an unencrypted private key to a local JSON file. Anyone who obtains that file can control the associated test identity. Use disposable test keys only. Never commit wallet files or private keys.

## Network safety

The development TCP peer protocol has no peer authentication or transport encryption and has only basic message-size limits. Do not expose a node to the public internet or connect it to unknown peers. It is not hardened against denial-of-service, malicious peers, eclipse attacks, or malformed traffic beyond the current validation checks.
