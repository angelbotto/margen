"""Error reporting and access log, both off unless their environment variable is set."""
import logging
import os
import sys

access_log = logging.getLogger('margen.access')


def init(component):
    if os.environ.get('MARGEN_ACCESS_LOG') == '1' and not access_log.handlers:
        access_log.addHandler(logging.StreamHandler(sys.stdout))
        access_log.setLevel(logging.INFO)
        access_log.propagate = False
    dsn = os.environ.get('MARGEN_SENTRY_DSN')
    if not dsn:
        return
    import sentry_sdk
    # No identities, request bodies or local variables: documents and tokens stay on the NAS.
    sentry_sdk.init(dsn=dsn, environment=os.environ.get('MARGEN_ENVIRONMENT', 'production'),
                    send_default_pii=False, include_local_variables=False, max_request_body_size='never',
                    traces_sample_rate=0,
                    # Outgoing URLs can be secrets (channel webhooks), and their hosts are chosen by users.
                    before_breadcrumb=lambda crumb, hint: None if crumb.get('category') == 'httplib' else crumb,
                    trace_propagation_targets=[])
    sentry_sdk.set_tag('component', component)


def report(error):
    if os.environ.get('MARGEN_SENTRY_DSN'):
        import sentry_sdk
        sentry_sdk.capture_exception(error)
