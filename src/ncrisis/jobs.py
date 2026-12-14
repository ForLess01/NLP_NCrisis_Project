"""Bounded local background worker. Jobs persist, execution is process-local."""
from concurrent.futures import ThreadPoolExecutor
import threading
import time
from .providers import ProviderError
from .evaluation import evaluate


class Jobs:
    def __init__(self, store, providers):
        self.store, self.providers = store, providers
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix='ncrisis')
        self.slots = threading.BoundedSemaphore(4)

    def submit_analysis(self, ids, provider):
        if not self.slots.acquire(blocking=False):
            raise ValueError('Worker queue is full; wait for current jobs')
        identifier = self.store.create_job('analysis', provider, len(ids))
        self.pool.submit(self._analysis, identifier, ids, provider)
        return identifier

    def _analysis(self, identifier, ids, provider):
        success = failed = 0
        self.store.update_job(identifier, status='running')
        try:
            for index, document_id in enumerate(ids):
                start = time.monotonic()
                model = None
                try:
                    document = self.store.document(document_id)
                    events, model = self.providers.analyze(provider, document['text'], language=document['language'])
                    self.store.analyze(document_id, provider, events)
                    self.store.trace(document_id, provider, model, 'success', duration_ms=(time.monotonic()-start)*1000, evidence=getattr(events, 'provider_evidence', {}))
                    success += 1
                except Exception as exc:
                    code = str(exc) if isinstance(exc, ProviderError) else 'analysis_failed'
                    model = getattr(exc, 'model', None) or model
                    evidence = getattr(exc, 'evidence', {})
                    self.store.trace(document_id, provider, model, 'uncertain' if code == 'provider_uncertain' else 'failed', error_code=code, evidence=evidence)
                    self.store.fail_document(document_id, 'unsupported' if code == 'unsupported_language' else 'failed')
                    failed += 1
                self.store.update_job(identifier, processed=index+1, succeeded=success, failed=failed)
            self.store.update_job(identifier, status='partial' if failed and success else 'failed' if failed else 'success', error='One or more documents were not completed; inspect provider attempts for HTTP errors or explicit abstention, then retry deliberately' if failed else None)
        except Exception:
            self.store.update_job(identifier, status='failed', error='Worker failed; submit a new job')
        finally:
            self.slots.release()

    def submit_evaluation(self, provider, gold):
        if not self.slots.acquire(blocking=False):
            raise ValueError('Worker queue is full; wait for current jobs')
        identifier = self.store.create_job('evaluation', provider, 1)
        self.pool.submit(self._evaluation, identifier, provider, gold)
        return identifier

    def _evaluation(self, identifier, provider, gold):
        self.store.update_job(identifier, status='running')
        try:
            self.store.save_evaluation(evaluate(self.providers, provider, gold))
            self.store.update_job(identifier, status='success', processed=1, succeeded=1)
        except Exception as exc:
            self.store.update_job(identifier, status='failed', processed=1, failed=1, error=str(exc) if isinstance(exc, ProviderError) else 'Evaluation failed')
        finally:
            self.slots.release()

    def close(self):
        self.pool.shutdown(wait=True)
