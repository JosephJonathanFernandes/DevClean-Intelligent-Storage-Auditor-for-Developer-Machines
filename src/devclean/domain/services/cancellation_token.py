"""Thread-safe cancellation token for cooperative scan cancellation."""

from threading import Event


class CancellationToken:
    """A thread-safe cancellation token.

    Wraps a :class:`threading.Event`. Once :meth:`cancel` is called the event is
    set and every subsequent call to :meth:`is_cancelled` (or reads of the
    :attr:`cancelled` property) returns ``True``. Cancellation is irreversible:
    there is no ``reset`` by design so that a cancelled scan can never be
    resumed accidentally.
    """

    def __init__(self) -> None:
        self._event = Event()

    def is_cancelled(self) -> bool:
        """Return ``True`` if cancellation has been requested."""
        return self._event.is_set()

    def cancel(self) -> None:
        """Request cancellation.

        Idempotent and thread-safe. Calling this multiple times has no
        additional effect.
        """
        self._event.set()

    @property
    def cancelled(self) -> bool:
        """Return ``True`` if cancellation has been requested."""
        return self.is_cancelled()
