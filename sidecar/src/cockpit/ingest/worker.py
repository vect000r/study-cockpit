import importlib
import multiprocessing
from multiprocessing.connection import Connection
from pathlib import Path

from cockpit.ingest.models import Converter, IngestError, RawDocument
from cockpit.settings import Settings

DEFAULT_CONVERTER = "cockpit.ingest.convert:DoclingConverter"
KILL_GRACE_SECONDS = 5


def load_converter(spec: str, settings: Settings) -> Converter:
    module_name, _, attribute = spec.partition(":")
    factory = getattr(importlib.import_module(module_name), attribute)
    return factory(settings)


def child_main(pipe: Connection, spec: str, settings: Settings, path: Path, ocr: bool) -> None:
    try:
        document = load_converter(spec, settings).convert(path, ocr)
        pipe.send(("ok", document.model_dump_json()))
    except IngestError as error:
        pipe.send(("error", (error.code, str(error))))
    except Exception as error:
        pipe.send(("error", ("conversion_failed", f"Conversion failed: {type(error).__name__}")))
    finally:
        pipe.close()


def run_in_child(
    spec: str, settings: Settings, path: Path, ocr: bool, timeout: float
) -> RawDocument:
    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(
        target=child_main, args=(sender, spec, settings, path, ocr), daemon=True
    )
    process.start()
    sender.close()
    try:
        if not receiver.poll(timeout):
            raise IngestError("timeout", f"Conversion timed out after {timeout:g} s")
        try:
            status, payload = receiver.recv()
        except EOFError as error:
            raise IngestError("no_result", "Conversion process ended without a result") from error
    finally:
        receiver.close()
        if process.is_alive():
            process.kill()
        process.join(KILL_GRACE_SECONDS)
    if status != "ok":
        raise IngestError(*payload)
    return RawDocument.model_validate_json(payload)
