import asyncio
import logging
import signal
from typing import Any

import boto3

from financial_ai.application.credit_analysis_agent import CreditAnalysisAgent
from financial_ai.domain.entities.credit_policy import CreditPolicy
from financial_ai.infrastructure.bedrock import create_bedrock_llm
from financial_ai.infrastructure.config import AppConfig
from financial_ai.infrastructure.database import build_engine, build_session_factory
from financial_ai.infrastructure.logging import setup_logging, setup_otel
from financial_ai.infrastructure.repositories.credit_analysis_repository import (
    CreditAnalysisRepository,
)
from financial_ai.infrastructure.repositories.credit_proposal_repository import (
    CreditProposalRepository,
)
from financial_ai.worker.message_handler import MessageHandler

logger = logging.getLogger(__name__)

_sqs_client: Any = None


def _get_sqs_client(config: AppConfig) -> Any:
    global _sqs_client
    if _sqs_client is None:
        _sqs_client = boto3.client(
            "sqs",
            region_name=config.AWS_DEFAULT_REGION,
        )
    return _sqs_client


async def _poll_once(sqs_client: Any, queue_url: str) -> list[dict]:
    response = await asyncio.to_thread(
        sqs_client.receive_message,
        QueueUrl=queue_url,
        MaxNumberOfMessages=10,
        WaitTimeSeconds=20,
    )
    return response.get("Messages", [])


async def _delete_message(
    sqs_client: Any, queue_url: str, receipt_handle: str
) -> None:
    await asyncio.to_thread(
        sqs_client.delete_message,
        QueueUrl=queue_url,
        ReceiptHandle=receipt_handle,
    )


async def _process_message(
    message: dict,
    sqs_client: Any,
    queue_url: str,
    handler: MessageHandler,
) -> None:
    """Call handler then delete the SQS message on success (AD-15)."""
    try:
        await handler.handle(message)
    except Exception as exc:
        logger.error(
            "Message handler raised unrecoverable error; not deleting: %s",
            exc,
            extra={"message_id": message.get("MessageId")},
        )
        return
    await _delete_message(sqs_client, queue_url, message["ReceiptHandle"])


async def _run_loop(
    sqs_client: Any,
    queue_url: str,
    shutdown_event: asyncio.Event,
    handler: MessageHandler,
) -> None:
    active_tasks: set[asyncio.Task] = set()

    while not shutdown_event.is_set():
        try:
            messages = await _poll_once(sqs_client, queue_url)
        except Exception as exc:
            logger.error("SQS poll error: %s", exc)
            await asyncio.sleep(1)
            continue

        for message in messages:
            task = asyncio.create_task(
                _process_message(message, sqs_client, queue_url, handler)
            )
            active_tasks.add(task)
            task.add_done_callback(active_tasks.discard)

    if active_tasks:
        await asyncio.gather(*active_tasks, return_exceptions=True)


async def main() -> None:
    setup_logging("financial-ai-worker")
    setup_otel("financial-ai-worker")
    config = AppConfig()

    engine = build_engine(config.DATABASE_URL.get_secret_value())
    session_factory = build_session_factory(engine)

    analysis_repo = CreditAnalysisRepository()
    proposal_repo = CreditProposalRepository()
    llm = create_bedrock_llm(config)

    def _agent_factory(policy: CreditPolicy) -> CreditAnalysisAgent:
        return CreditAnalysisAgent(llm, policy)

    semaphore = asyncio.Semaphore(5)
    handler = MessageHandler(
        session_factory=session_factory,
        analysis_repo=analysis_repo,
        proposal_repo=proposal_repo,
        agent_factory=_agent_factory,
        semaphore=semaphore,
    )

    sqs_client = _get_sqs_client(config)
    shutdown_event = asyncio.Event()
    loop = asyncio.get_running_loop()

    def _on_signal(sig: signal.Signals) -> None:
        logger.info("Signal %s received; shutting down", sig.name)
        shutdown_event.set()

    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, _on_signal, sig)
    except NotImplementedError:
        # Windows: loop.add_signal_handler is not available
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda s, _f, _sig=sig: _on_signal(signal.Signals(_sig)))

    logger.info("Worker started; polling %s", config.SQS_QUEUE_URL)
    try:
        await _run_loop(sqs_client, config.SQS_QUEUE_URL, shutdown_event, handler)
    finally:
        await engine.dispose()
    logger.info("Worker stopped cleanly")


def run_worker() -> None:
    """Entry point for the financial-ai-worker console script."""
    asyncio.run(main())
