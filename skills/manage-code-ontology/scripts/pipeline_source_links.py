"""Rebuildable source-name links; uniqueness never establishes execution association."""
from collections import Counter
import json


def module_scope(path):
    return path.split('/src/',1)[0] if '/src/' in path else path.split('/',1)[0]


def resolve(db_list, scratch, identify, check=lambda:None):
    scratch.execute('CREATE TABLE source_links(category TEXT,key TEXT,scope TEXT,payload TEXT)')
    scratch.execute('CREATE INDEX source_links_lookup ON source_links(category,key,scope)')
    def targets(row):
        if row.get('operation')=='http_endpoint' and row.get('routePath'):
            yield 'route',row['routePath']
        if row.get('framework')=='MyBatis' and row.get('operation') in {'select','insert','update','delete','sql','resultMap'} and row.get('qualifiedName'):
            yield 'mapper',row['qualifiedName']
        if row.get('type') in {'SchemaTable','SchemaColumn'}:
            yield 'schema',row.get('qualifiedName','').casefold()
        if row.get('type')=='UiScriptHandler':yield 'handler',row['name']
        if row.get('type')=='Method' and row.get('owner'):
            yield 'java_method',row['owner']+'#'+row['name']
        if row.get('language')=='Java' and row.get('type') in {'Class','Interface','Enum','Record'} and row.get('qualifiedName'):
            yield 'java_type',row['qualifiedName']
    for db in db_list:
        for i,(encoded,) in enumerate(db.execute("SELECT payload FROM records WHERE kind IN ('framework','symbol') ORDER BY id")):
            if i%256==0:check()
            row=json.loads(encoded)
            for category,key in targets(row):
                scratch.execute('INSERT INTO source_links VALUES(?,?,?,?)',(category,key,module_scope(row['path']),encoded))
    scratch.commit();counts=Counter()
    for db in db_list:
        # Read authoritative local facts, so derived records are never re-fed
        # as inputs and a refresh cannot retain stale bindings.
        for i,(encoded,) in enumerate(db.execute('SELECT facts FROM files ORDER BY path')):
            if i%128==0:check()
            facts=json.loads(encoded);methods=[r for r in facts['records'] if r.get('type')=='Method']
            additions=[]
            def link(row,predicate,category=None,key=None,local=None):
                if local is not None:candidates=local[:3]
                elif not key:candidates=[]
                else:
                    candidates=[json.loads(v[0]) for v in scratch.execute('SELECT payload FROM source_links WHERE category=? AND key=? AND scope=? LIMIT 3',(category,key,module_scope(facts['path'])))]
                    if not candidates:
                        candidates=[json.loads(v[0]) for v in scratch.execute('SELECT payload FROM source_links WHERE category=? AND key=? LIMIT 3',(category,key))]
                status='unique_source_candidate' if len(candidates)==1 else 'ambiguous' if candidates else 'unresolved'
                result={k:row[k] for k in ('path','module','modulePath','language','sourceDigest','span')}
                result.update(id=identify('source-link',row['id'],predicate),kind='assertion',name=predicate,
                    subject=row['id'],predicate=predicate,sourceRecordId=row['id'],targetName=key,
                    resolution=status,candidateCountLowerBound=len(candidates),basis='source_name_or_lexical_range_match',
                    status='runtime_unknown',ruleVersion='source-links-1',runtimeVerified=False,
                    limitations=['unique_name_not_runtime_dispatch_or_database_binding','schema_match_not_live_column_or_foreign_key'])
                if len(candidates)==1:
                    result.update(object=candidates[0]['id'],targetPath=candidates[0]['path'],targetSourceDigest=candidates[0]['sourceDigest'])
                additions.append(result);counts[predicate+':'+status]+=1
                return result
            for row in facts['records']:
                if (row.get('kind')=='callsite' and row.get('invocationKind')=='method' and row.get('resolution')!='exact'
                        and len(row.get('receiverTypes',[]))==1 and type(row.get('argumentCount')) is int):
                    receiver=row['receiverTypes'][0];key=receiver+'#'+row['name'];arity=row['argumentCount']
                    candidates=[]
                    # Same receiver FQN and method spelling are source evidence,
                    # without choosing a classpath, overload or injected object.
                    for target_index,(encoded_target,) in enumerate(scratch.execute('SELECT payload FROM source_links WHERE category=? AND key=?',('java_method',key))):
                        if target_index%256==0:check()
                        target=json.loads(encoded_target);parameters=target.get('parameterTypeReferences',[])
                        varargs=bool(parameters and parameters[-1].get('varargs'))
                        size=len(target.get('parameterTypes',[]))
                        if arity==size or varargs and arity>=size-1:candidates.append(target)
                        if len(candidates)>=3:break
                    owner=[m for m in methods if m.get('originalSymbolId')==row.get('caller')]
                    if candidates and len(owner)==1:
                        relation=link(row,'JAVA_TYPED_METHOD_CANDIDATE',key=key,local=candidates)
                        relation.update(subject=owner[0]['id'],callsiteId=row['id'],receiverType=receiver,
                            argumentCount=arity,classpath='UNKNOWN',basis='lexically_typed_receiver_name_and_arity_candidate')
                        relation['limitations'].extend(['overload_accessibility_inheritance_and_injected_instance_unverified','no_cross_module_exact_call_or_execution_asserted'])
                    else:counts['JAVA_TYPED_METHOD_CANDIDATE:unresolved']+=1
                if row.get('operation')=='http_endpoint':
                    line=row.get('handlerDeclarationLine');name=row.get('handlerName')
                    local=[m for m in methods if m['name']==name and line and m.get('declarationSpan',m['span'])['lineStart']<=line<=m.get('declarationSpan',m['span'])['lineEnd']]
                    link(row,'ENDPOINT_HANDLER_CANDIDATE',local=local)
                if row.get('framework')=='MyBatis':
                    for field,predicate in (('declaredParameterType','MYBATIS_PARAMETER_TYPE_CANDIDATE'),('declaredResultType','MYBATIS_RESULT_TYPE_CANDIDATE')):
                        if field in row:
                            binding=link(row,predicate,'java_type',row.get(field))
                            binding['limitations'].append('type_aliases_and_effective_result_or_parameter_binding_unverified')
                if row.get('name')=='UiRequestCandidate' or row.get('type')=='UiForm':
                    link(row,'UI_ENDPOINT_CANDIDATE','route',row.get('targetPath'))
                if row.get('predicate')=='UI_EVENT_HANDLER':
                    link(row,'UI_HANDLER_CANDIDATE','handler',row.get('handlerName'))
                if row.get('predicate')=='MYBATIS_STATEMENT_CALL':
                    link(row,'JAVA_MAPPER_DECLARATION_CANDIDATE','mapper',row.get('targetName'))
                    line=row['span']['lineStart']
                    local=[m for m in methods if m.get('bodySpan',{}).get('lineStart',10**9)<=line<=m.get('bodySpan',{}).get('lineEnd',-1)]
                    link(row,'STATEMENT_CALL_OWNER_CANDIDATE',local=local)
                if row.get('predicate') in {'MYBATIS_INCLUDE','MYBATIS_RESULT_MAP'} and 'object' not in row:
                    link(row,'MYBATIS_CROSS_FILE_REFERENCE_CANDIDATE','mapper',row.get('targetName'))
                if (row.get('predicate') == 'SQL_COLUMN_REFERENCE'
                        or row.get('predicate') == 'SQL_REFERENCES' and row.get('relationKind') == 'relation_candidate'):
                    name=row.get('targetName');link(row,'SQL_DOCUMENT_SCHEMA_CANDIDATE','schema',name.casefold() if name else None)
            for row in additions:
                db.execute('INSERT OR REPLACE INTO records VALUES(?,?,?,?,?,?)',(row['id'],row['kind'],row['name'],facts['path'],facts['module'],json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(',',':'))))
        db.commit()
    return dict(counts)
