"""Explicit lexical module scopes, without executing Gradle or choosing a classpath.

Legacy single-index callers remain strict. Pipeline scopes never connect duplicate
FQNs in different modules, source sets or file fallback scopes.
"""
from collections import defaultdict, Counter
import hashlib
import code_ontology_core as core


def source_scope(path):
    parts = path.split('/')
    for i, part in enumerate(parts[:-1]):
        if part == 'src' and i + 1 < len(parts):
            return '/'.join(parts[:i] + ['src', parts[i + 1]])
    return '/'.join(parts[:-1]) or '.'


class ScopedIndexes:
    def __init__(self, sources, source_encodings=None, *, lazy=False):
        self.groups = defaultdict(dict)
        self.paths = {}
        self.failures = {}
        self.encodings = source_encodings or {}
        self.active_scope = None
        self.active = None
        self.call_counts=Counter();self.index_hashes=[]
        self.accepted_scopes=set();self.lazy=lazy
        for path, text in sources.items():
            self.groups[source_scope(path)][path] = text
        # Build each scope once for inventory, retaining its sources for lazy
        # one-scope access during ordered file analysis. Memory stays bounded.
        self.coverage = {'scope': 'lexical_module_and_source_set', 'scopes': len(self.groups),
                         'files': len(sources), 'fallbackFiles': 0, 'failedFiles': 0,
                         'crossModuleClasspath': 'UNKNOWN', 'runtimeVerified': False}
        if lazy:
            for scope,texts in self.groups.items():
                for path in texts:self.paths[path]=scope
            return
        for scope, texts in list(self.groups.items()):
            try:
                self._accept(scope,self._build(scope, texts))
                for path in texts:self.paths[path] = scope
            except core.DuplicateDeclarationError:
                del self.groups[scope]
                for path, text in texts.items():
                    fallback = scope + '/file:' + hashlib.sha256(path.encode()).hexdigest()
                    try:
                        self._accept(fallback,self._build(fallback, {path:text}))
                        self.groups[fallback] = {path:text}; self.paths[path] = fallback
                        self.coverage['fallbackFiles'] += 1
                    except core.DuplicateDeclarationError:
                        self.failures[path] = 'duplicate_declarations_within_file'
        self.coverage['failedFiles'] = len(self.failures)

    def _build(self, scope, texts):
        return core.build_java_index(texts, source_encodings=self.encodings, identity_scope=scope)

    def _accept(self,scope,index):
        if scope in self.accepted_scopes:return
        self.accepted_scopes.add(scope)
        row=index.summary();self.call_counts.update(row['counts']);self.index_hashes.append(index.fingerprint)

    def summary(self):
        return {'scope':self.coverage,'indexHash':hashlib.sha256('\n'.join(sorted(self.index_hashes)).encode()).hexdigest(),
                'status':'PARTIAL','counts':dict(self.call_counts),'denominator':sum(self.call_counts.values()),
                'numerator':self.call_counts['exact'],'wholeSourceDenominator':None,
                'denominatorDefinition':'Recognized invocation sites in successfully indexed lexical Java scopes; failed files and cross-module bindings excluded explicitly.'}

    def for_file(self, path):
        if path in self.failures:
            raise core.DuplicateDeclarationError(self.failures[path])
        scope = self.paths[path]
        if self.active_scope != scope:
            try:self.active = self._build(scope, self.groups[scope])
            except core.DuplicateDeclarationError:
                texts=self.groups[scope]
                if len(texts)==1:
                    self.failures[path]='duplicate_declarations_within_file'
                    self.coverage['failedFiles']=len(self.failures)
                    raise
                del self.groups[scope]
                for selected,text in texts.items():
                    fallback=scope+'/file:'+hashlib.sha256(selected.encode()).hexdigest()
                    self.groups[fallback]={selected:text};self.paths[selected]=fallback
                self.coverage['fallbackFiles']+=len(texts)
                return self.for_file(path)
            self._accept(scope,self.active)
            self.active_scope = scope
        return self.active


def build_scoped_indexes(sources, source_encodings=None, *, lazy=False):
    return ScopedIndexes(sources, source_encodings,lazy=lazy)
