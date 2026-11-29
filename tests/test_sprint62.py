"""Regression tests for strategy propagation, explicit vector import and preparation."""
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import sprint62_benchmark as control
from sprint62_artifacts import labels, classic_recall
from nubbix_assist import generation_evaluation as ev
from nubbix_assist.embeddings import FakeEmbeddingProvider
from nubbix_assist.index_schema import embedding_text
from nubbix_assist.vector_store import ChromaVectorStore


class Sprint62Tests(unittest.TestCase):
    def setUp(self):
        self.dataset = json.loads(Path('data/golden/retrieval-v1.json').read_text(encoding='utf-8'))
        self.config = ev.EmbeddingConfig(token_policy='remote-count-v1')

    def source(self, root):
        identity = {'backend': 'google', 'embedding': self.config.identity(),
            'dataset_snapshot': self.dataset, 'dataset_hash': ev.digest(ev.canonical(self.dataset)),
            'question_ids': [q['id'] for q in self.dataset['questions']],
            'implementation_hashes': ev._code_hashes()}
        cp = ev.Checkpoint(root/'source', identity)
        for q in self.dataset['questions']:
            cp.state['stages']['embedding/'+ev.digest(q['question'])] = {'value': [1.0]+[0.0]*767, 'attempts': 1}
        cp.state['stages']['hybrid/HR01/generation'] = {'value': 'must not import', 'attempts': 1}
        cp.save()
        return root/'source/checkpoint.json'

    def test_both_strategies_resume_identity_report_and_default(self):
        with tempfile.TemporaryDirectory() as temp:
            for strategy, count in (('fixed_size',21), ('structure_aware',18)):
                path = Path(temp)/strategy
                report = ev.evaluate(self.dataset, Path('data/corpus'), path, strategy=strategy,
                    modes=('hybrid',), question_ids=['HR06'])
                self.assertEqual(report['retrieval']['strategy'], strategy)
                self.assertEqual(report['manifest']['strategy'], strategy)
                self.assertEqual(report['manifest']['chunk_count'],count)
                self.assertIn('## '+strategy+' + hybrid', (path/'summary.md').read_text())
                self.assertEqual(report, ev.evaluate(self.dataset,Path('data/corpus'),path,strategy=strategy,
                    modes=('hybrid',), question_ids=['HR06'],resume=True))
                other = 'fixed_size' if strategy=='structure_aware' else 'structure_aware'
                with self.assertRaises(ValueError):
                    ev.evaluate(self.dataset,Path('data/corpus'),path,strategy=other,
                        modes=('hybrid',),question_ids=['HR06'],resume=True)
            default=ev.evaluate(self.dataset,Path('data/corpus'),Path(temp)/'default', question_ids=['HR01'])
            self.assertEqual(default['retrieval']['strategy'],'structure_aware')

    def test_cli_fixed_size(self):
        with tempfile.TemporaryDirectory() as temp, redirect_stdout(io.StringIO()):
            path=Path(temp)/'run'
            self.assertEqual(ev.main(['--strategy','fixed_size','--modes','hybrid','--question-ids','HR01','--output',str(path)]),0)
            self.assertEqual(control.read(path/'report.json')['manifest']['strategy'],'fixed_size')

    def test_fixed_size_preflight_before_api(self):
        with tempfile.TemporaryDirectory() as temp, patch('nubbix_assist.vector_store.ChromaVectorStore') as store, \
                patch('nubbix_assist.embeddings.GoogleEmbeddingProvider') as provider:
            store.return_value.is_current.return_value=False
            with self.assertRaises(ValueError):
                ev.evaluate(self.dataset,Path('data/corpus'),Path(temp)/'run',strategy='fixed_size',backend='google',
                    allow_api=True,generator_model='explicit',judge_model='explicit',index_dir=Path(temp))
            self.assertEqual(store.return_value.is_current.call_args.args[0].strategy,'fixed_size')
            provider.assert_not_called()

    def test_import_only_vectors_and_reject_hash_identity_dimensions_question(self):
        with tempfile.TemporaryDirectory() as temp:
            source=self.source(Path(temp))
            original=control.read(source)
            records,vectors,provenance=control.imported_embeddings(source,control.sha(source),self.dataset,self.config,ev)
            self.assertEqual(len(records),30)
            self.assertTrue(all(k.startswith('embedding/') for k in records))
            self.assertEqual(provenance['vector_count'],30)
            with self.assertRaises(ValueError):
                control.imported_embeddings(source,'0'*64,self.dataset,self.config,ev)
            for mutate in (
                lambda state: state['identity']['embedding'].update(dimensions=128),
                lambda state: state['identity']['embedding'].update(token_policy='utf8-budget-v1'),
                lambda state: state['identity']['dataset_snapshot']['questions'][0].update(question='altered'),
                lambda state: state['stages']['embedding/'+ev.digest(self.dataset['questions'][0]['question'])].update(value=[1.0]),
                lambda state: state['stages']['embedding/'+ev.digest(self.dataset['questions'][0]['question'])].update(value=[2.0]+[0.0]*767)):
                changed=deepcopy(original);mutate(changed['state'])
                changed['hash']=ev.digest(ev.canonical(changed['state']))
                control.write(source,changed)
                with self.assertRaises((ValueError, RuntimeError)):
                    control.imported_embeddings(source,control.sha(source),self.dataset,self.config,ev)

    def test_labels_split_units_and_classical_recall(self):
        artifact=labels(self.dataset,Path('data/corpus'),ev)
        fixed={q['question_id']:q for q in artifact['strategies']['fixed_size']['questions']}
        self.assertTrue(any(e['requires_union'] for e in fixed['HR06']['evidence']))
        self.assertTrue(fixed['HR06']['relevant_chunk_ids'])
        self.assertEqual(fixed['OO01']['relevant_chunk_ids'],[])
        self.assertEqual(classic_recall(['a','b'],['a','a','b'],2),.5)
        self.assertIsNone(classic_recall([],['x'],3))

    def test_prepare_new_rankings_no_api_and_preflight_detects_static_tampering(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);source=self.source(root)
            docs,chunks,params=ev.prepare_chunks(Path('data/corpus'),'fixed_size')
            store=ChromaVectorStore(root/'index')
            try:
                vectors=FakeEmbeddingProvider(768).embed_documents([embedding_text(c) for c in chunks])
                store.write(chunks,vectors,ev.build_manifest(docs,chunks,'fixed_size',params,self.config))
            finally: store.close()
            with patch('socket.socket.connect',side_effect=AssertionError('network forbidden')), \
                    patch.object(ev,'GoogleGenerationProvider',side_effect=AssertionError('provider forbidden')):
                control.prepare(Path('.'),source,control.sha(source),root/'run',root/'index',ev)
                cp,identity,_,_=control.preflight(Path('.'),root/'run',ev)
                self.assertEqual(len(cp.state['stages']),60)
                self.assertFalse(any(k.endswith(('/generation','/grounding','/coverage')) for k in cp.state['stages']))
                self.assertEqual(identity['retrieval']['strategy'],'fixed_size')
                self.assertEqual(control.read(root/'run/preparation.json')['calls']['total_max_without_retries'],87)
                calls=[]
                class OfflineProviders:
                    def __init__(self,*args): self.judge_fake=ev.FakeJudge()
                    def generate(self,**kwargs):
                        calls.append('generation')
                        return json.dumps({'system_answer':'Sin evidencia suficiente.', 'abstained':True,'cited_chunk_ids':[]})
                    def judge(self,**kwargs):
                        calls.append(kwargs['task'])
                        return self.judge_fake.judge(**kwargs)
                    def close(self): pass
                argv=['run','--repo',str(Path('.').resolve()),'--output',str(root/'run'),
                    '--allow-api','--max-calls','2','--rpm-limit','10']
                with patch.object(control,'Providers',OfflineProviders), patch('nubbix_assist.bootstrap.load_local_env'), redirect_stdout(io.StringIO()):
                    self.assertEqual(control.main(argv),2)
                    first=control.read(root/'run/checkpoint.json')['state']['stages']['hybrid/HR01/generation']
                    argv[argv.index('--max-calls')+1]='1'
                    self.assertEqual(control.main(argv),2)
                    self.assertEqual(calls,['generation','coverage','generation'])
                    self.assertEqual(control.read(root/'run/checkpoint.json')['state']['stages']['hybrid/HR01/generation'],first)
                    self.assertEqual(control.read(root/'run/status.json')['remote_attempts_reserved'],3)
                cp,_,_,_=control.preflight(Path('.'),root/'run',ev)
                cp.state['stages']['hybrid/HR01/retrieval']['attempts']=999;cp.save()
                with self.assertRaises(ValueError):control.preflight(Path('.'),root/'run',ev)


if __name__=='__main__':
    unittest.main()
