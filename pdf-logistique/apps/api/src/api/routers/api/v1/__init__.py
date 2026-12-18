"""The authenticated API the web app calls; the gateway signs requests in before they reach here."""

from fastapi import Depends

dependencies: tuple[Depends, ...] = ()
