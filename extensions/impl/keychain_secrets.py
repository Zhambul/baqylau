# Copyright (c) 2026 Zhambyl Yermagambet
"""Store extension secret values in the macOS Keychain through the keyring library."""

# The daemon start makes this store but reads no secret. So each operation
# loads the keyring library when it runs, and the start does not load it.
from dataclasses import dataclass

from extensions.secret_store_contract import SecretStore

SERVICE_PREFIX = "baqylau.extension"


@dataclass(frozen=True)
class KeychainSecretStore(SecretStore):
    """Use one Keychain service per owner and one account per reference name."""

    service_prefix: str = SERVICE_PREFIX

    def read_secret(self, owner: str, name: str) -> str | None:
        """Read one stored value.

        Returns:
            The value, or None when the user has stored none.

        """
        import keyring  # noqa: PLC0415 -- Load on use; see the module note.

        return keyring.get_password(self._service(owner), name)

    def write_secret(self, owner: str, name: str, secret: str) -> None:
        """Store or replace one value."""
        import keyring  # noqa: PLC0415 -- Load on use; see the module note.

        keyring.set_password(self._service(owner), name, secret)

    def delete_secret(self, owner: str, name: str) -> None:
        """Remove one value; a missing value is not an error."""
        import keyring  # noqa: PLC0415 -- Load on use; see the module note.
        from keyring.errors import PasswordDeleteError  # noqa: PLC0415 -- Load on use; see the module note.

        try:
            keyring.delete_password(self._service(owner), name)
        except PasswordDeleteError:
            return

    def _service(self, owner: str) -> str:
        return f"{self.service_prefix}.{owner}"
