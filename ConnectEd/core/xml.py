from typing          import Self, Protocol, Any, cast, runtime_checkable
from collections.abc import Callable, Mapping

from PyQt6.QtCore    import QXmlStreamWriter, QXmlStreamReader, \
                            QBuffer, QFile, QIODevice, QByteArray, QMimeData, QSaveFile
from PyQt6.QtWidgets import QApplication

from ..app  import logger

from .check import checked
from .defs  import APP_NAME, MIME_TYPE
from .utils import cleanPath, cleanText, diskPath


XmlHandler = Callable[[QXmlStreamReader], Any]


def cleanXmlText(name : str, value : str, block : bool = False) -> str:
    """``cleanText`` for an attribute about to be written. Logs any change."""
    clean = cleanText(value, block)
    if clean != value:
        logger().warning(f"Took control characters out of {name}: {value!r}")
    return clean


class XmlWriter(QXmlStreamWriter):
    """Takes out characters that XML cannot hold. One of them would otherwise
    set the writer's error, and fail the save."""

    def writeAttribute(self : Self, name : str, value : str) -> None:  # pyright: ignore[reportIncompatibleMethodOverride]
        super().writeAttribute(name, cleanXmlText(name, value))


class XmlProtocol(Protocol):
    def toXml(self : Self, xw : QXmlStreamWriter) -> None:
        ...

    @classmethod
    def fromXml(cls : type[Self], xr : QXmlStreamReader) -> Self:
        ...


@runtime_checkable
class FileXmlProtocol(XmlProtocol, Protocol):
    def path(self : Self) -> str:
        ...

    def setPath(self : Self, path : str) -> None:
        ...


def toXmlStartElement(
    xw         : QXmlStreamWriter,
    tag        : str,
    attributes : dict[str, str] | None = None
) -> None:
    xw.writeStartElement(tag)
    if attributes is not None:
        for name, value in attributes.items():
            xw.writeAttribute(name, value)


def toXmlEndElement(xw : QXmlStreamWriter) -> None:
    xw.writeEndElement()


def fromXml(
    xr   : QXmlStreamReader,
    xref : Mapping[str, XmlHandler | type],  # tag : handler mapping
    ptag : str | None = None,                # parent tag
) -> list[Any]:
    output = []
    while not xr.atEnd():
        if ptag is not None and xr.isEndElement() and xr.name() == ptag:
            break
        if xr.isStartElement():
            tag = xr.name()
            handler = xref.get(tag)
            if handler is None:
                logger().warning(f"Unknown element: {tag}")
            else:
                if isinstance(handler, type):
                    obj = cast(type[XmlProtocol], handler).fromXml(xr)
                else:
                    obj = handler(xr)
                if obj is not None:
                    output.append(obj)
        xr.readNext()
    return output


def fromXmlWrapper(
    xr   : QXmlStreamReader,
    tag  : str,
    xref : Mapping[str, XmlHandler | type]
) -> tuple[list[Any], dict[str, str]]:
    if not xr.readNextStartElement() or xr.name() != tag:
        logger().warning(f"No {tag} element found")
        return [], {}
    attributes = {str(a.name()): str(a.value()) for a in xr.attributes()}
    xr.readNext()
    return fromXml(xr, xref, ptag=tag), attributes


def xmlText(instance : FileXmlProtocol) -> str:
    """The XML that ``saveXml`` would write for ``instance``, as text."""
    buffer = QBuffer()
    # Not Text mode: the caller wants plain line feeds on every platform.
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    xw = XmlWriter(buffer)
    xw.setAutoFormatting(True)
    xw.setAutoFormattingIndent(2)
    xw.writeStartDocument()
    toXmlStartElement(xw, APP_NAME)
    instance.toXml(xw)
    toXmlEndElement(xw)
    xw.writeEndDocument()
    return bytes(buffer.data().data()).decode("utf-8")


def saveXml(
    instance : FileXmlProtocol,
    path     : str | None = None,
) -> str | None:
    if path is None:
        save_path = instance.path()
    else:
        save_path = cleanPath(path)
    if save_path == "":
        logger().warning(f"Document has no path to save to: {instance}")
        return None
    # QSaveFile writes a temporary file and replaces the target only on
    # commit(), so a failed save leaves the existing file untouched.
    file = QSaveFile(save_path)
    if not file.open(
        QIODevice.OpenModeFlag.WriteOnly | QIODevice.OpenModeFlag.Text
    ):
        logger().error(f"Failed to open {save_path} for writing: {file.errorString()}")
        return None
    try:
        xw = XmlWriter(file)
        xw.setAutoFormatting(True)
        xw.setAutoFormattingIndent(2)
        xw.writeStartDocument()
        toXmlStartElement(xw, APP_NAME)
        instance.toXml(xw)
        toXmlEndElement(xw)
        xw.writeEndDocument()
    except Exception:
        logger().exception(f"Failed to save {save_path}")
        file.cancelWriting()
        file.commit()  # discards the temporary file
        return None
    if xw.hasError():
        logger().error(f"Failed to write {save_path}: {file.errorString()}")
        file.cancelWriting()
        file.commit()
        return None
    if not file.commit():
        logger().error(f"Failed to save {save_path}: {file.errorString()}")
        return None
    return save_path


def loadXml(
    path     : str,
    elements : dict[str, type],
) -> FileXmlProtocol | None:
    """
    Load the first document element under ``<ConnectEd>`` from *path*.

    *elements* maps XML tag names to document classes (``fromXml`` handlers).
    Returns the loaded instance with ``setPath`` applied, or ``None`` on failure.

    Note: ``elements`` values are typed as ``type`` at runtime so typeguard accepts
    concrete ``Doc`` subclasses; static callers should pass ``type[FileXmlProtocol]``.
    """
    path = cleanPath(path)
    file = QFile(path)
    flag_enum = QIODevice.OpenModeFlag
    if not file.exists():
        logger().warning(f"{path} not found")
        return None
    if not file.open(flag_enum.ReadOnly | flag_enum.Text):
        logger().warning(f"Failed to open file {path} for reading")
        return None
    if file.size() == 0:
        logger().error(f"File is empty: {path}")
        return None
    xr = QXmlStreamReader(file)
    try:
        while not xr.atEnd():
            if xr.isStartElement() and xr.name() == APP_NAME:
                break
            xr.readNext()
        else:
            logger().error(f"No {APP_NAME} root element in {path}")
            return None
        while not xr.atEnd():
            xr.readNext()
            if xr.isEndElement() and xr.name() == APP_NAME:
                logger().error(f"No document element in {path}")
                return None
            if not xr.isStartElement():
                continue
            tag = xr.name()
            doc_cls = elements.get(tag)
            if doc_cls is None:
                logger().error(f"Unknown document tag {tag!r} in {path}")
                return None
            try:
                doc = cast(FileXmlProtocol, doc_cls.fromXml(xr))
            except Exception:
                logger().exception(f"Failed to load {path}")
                return None
            # A malformed or truncated file stops the reader part way, and
            # fromXml returns what it read so far. Never use a partial load.
            if xr.hasError():
                logger().error(
                    f"Failed to load {path}: line {xr.lineNumber()}: {xr.errorString()}"
                )
                return None
            doc.setPath(diskPath(path))
            return doc
    finally:
        file.close()
    return None


def copyXml(
    items    : XmlProtocol    | list[XmlProtocol],
    metadata : dict[str, str] | None = None
) -> None:
    """
    Copies the XML representation of the objects to the clipboard,
    enveloped inside a "Clipboard" element with metadata attributes.
    """
    if not isinstance(items, list):
        items = [items]
    buffer = QByteArray()
    xw = XmlWriter(buffer)
    xw.setAutoFormatting(True)
    xw.setAutoFormattingIndent(2)
    toXmlStartElement(xw, "Clipboard", metadata)
    for item in items:
        item.toXml(xw)
    toXmlEndElement(xw)
    mime_data = QMimeData()
    mime_data.setData(MIME_TYPE, buffer)
    if (clipboard := QApplication.clipboard()) is not None:
        clipboard.setMimeData(mime_data)


@checked
def pasteXml(
    xref : Mapping[str, type]
) -> tuple[list[Any], dict[str, str]]:
    """
    Builds objects from clipboard XML; returns them and envelope metadata.

    The map and the returned objects stay untyped as ``XmlProtocol``.
    Typeguard rejects ``classmethod fromXml`` as an instance method.
    """
    if (clipboard := QApplication.clipboard()) is None:
        return [], {}
    mime_data = clipboard.mimeData()
    if mime_data is None or not mime_data.hasFormat(MIME_TYPE):
        return [], {}
    xr = QXmlStreamReader(mime_data.data(MIME_TYPE))
    items, attributes = fromXmlWrapper(xr, "Clipboard", xref)
    return items, attributes


def clipboardHasData() -> bool:
    """
    Checks if the clipboard has data in the expected format.
    """

    if (clipboard := QApplication.clipboard()) is None:
        return False
    mime_data = clipboard.mimeData()
    return mime_data is not None and mime_data.hasFormat(MIME_TYPE)
