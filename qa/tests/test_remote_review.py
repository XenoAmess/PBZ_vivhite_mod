import argparse
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import run_baiqi_remote_review as review


def response(body=b'', status=200, headers=None):
    stream = BytesIO(body)
    stream.status = status
    stream.headers = headers or {}
    return stream


class RemoteReviewTest(unittest.TestCase):
    def setUp(self):
        self.out = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.work = self.out / 'work'
        self.work.mkdir()
        self.args = argparse.Namespace(service_url='http://render.example', queue_timeout=60, out=self.out,
                                       stall_timeout=120, donor=None, cc0_control=None)
        self.params = {'cases': ['arms_forward'], 'timeout_seconds': 1800}
        self.receipt = self.out / 'bifrost_submission.json'
        self.ids = {'id': 'bifrost-async', 'request_id': 'billing-request'}
        self.async_endpoint = f'{review.BIFROST_JOBS}/{self.ids["id"]}'
        self.render_endpoint = '/v1/render/jobs/render_owned'
        self.checks = [
            {'ready': True, 'accepting_jobs': True},
            {'data': [{'id': 'blender-review', 'configured': True}]},
        ]
        self.enterContext(patch.object(review, 'inputs_zip', side_effect=lambda file, *_: file.write_bytes(b'zip')))

    def test_resume_single_submission_after_queue_deadline(self):
        with (
            patch.object(review, 'response_json', side_effect=[*self.checks, {**self.ids, 'status': 'pending'}]),
            patch.object(review, 'request', side_effect=[response(), response(json.dumps(self.ids).encode(), 202)]) as http,
            patch.object(review.time, 'monotonic', side_effect=[100., 161.]),
        ):
            with self.assertRaisesRegex(TimeoutError, 'queue exceeded'):
                review.run_remote(self.args, self.params, {}, self.work)
        receipt = json.loads(self.receipt.read_text(encoding='utf-8'))
        self.assertEqual({key: receipt[key] for key in self.ids}, self.ids)
        upload, submit = http.call_args_list
        self.assertEqual(upload.args[1], f'/v1/render/assets/{receipt["render"]["input_sha256"]}')
        self.assertEqual(upload.kwargs['method'], 'PUT')
        self.assertEqual(submit.args[1], '/v1/async/images/generations')
        self.assertEqual(submit.kwargs['method'], 'POST')
        self.assertEqual(submit.kwargs['payload'], {
            'model': 'blender-review', 'prompt': 'PBZ 动作验收',
            'render_idempotency_key': receipt['render_idempotency_key'],
            'render': {'kind': 'blender_review', 'source_commit': review.REMOTE_RECIPE,
                       'input_sha256': receipt['render']['input_sha256'], 'params': self.params},
        })

        sha256 = review.hashlib.sha256(b'zip').hexdigest()
        completed = {**self.ids, 'status': 'completed', 'result': {'data': [
            {'url': f'http://worker.example{self.render_endpoint}/images/front.png'},
        ]}}
        metadata = {'id': 'render_owned', 'status': 'completed', 'result': {'sha256': sha256, 'bytes': 3}}
        manifest = {'gpu': 'test', 'render_seconds': 1., 'images': 1}
        with (
            patch.object(review, 'response_json', side_effect=[completed, metadata]) as query,
            patch.object(review, 'request', return_value=response(b'zip', headers={'X-Result-SHA256': sha256})) as http,
            patch.object(review, 'extract_verified', return_value=manifest) as verify,
        ):
            status = review.run_remote(self.args, self.params, {}, self.work)
        self.assertEqual([call.args[1] for call in query.call_args_list], [self.async_endpoint, self.render_endpoint])
        http.assert_called_once_with(self.args.service_url, self.render_endpoint + '/result', timeout=25)
        verify.assert_called_once_with(self.work / 'result.zip', self.work / 'result', sha256,
                                       self.params, {}, None, None)
        self.assertEqual((status['bifrost_id'], status['request_id'], status['job_id']),
                         (self.ids['id'], self.ids['request_id'], 'render_owned'))

    def test_lost_post_response_does_not_repeat_submission(self):
        with (
            patch.object(review, 'response_json', side_effect=self.checks),
            patch.object(review, 'request', side_effect=[response(), TimeoutError('lost reply')]) as http,
        ):
            with self.assertRaisesRegex(TimeoutError, 'lost reply'):
                review.run_remote(self.args, self.params, {}, self.work)
            with self.assertRaisesRegex(RuntimeError, 'acceptance could not be confirmed'):
                review.run_remote(self.args, self.params, {}, self.work)
        self.assertEqual([call.kwargs['method'] for call in http.call_args_list], ['PUT', 'POST'])


if __name__ == '__main__':
    unittest.main()
