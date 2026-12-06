"""Source-bound Spring mapping and literal mapper-call candidates."""
import re

ROUTE = re.compile(r'^/?[A-Za-z0-9_./{}*?-]{0,511}$')
NAME = re.compile(r'^[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*$')
ANNOTATION = re.compile(r'@(?P<name>(?:org\.springframework\.web\.bind\.annotation\.)?(?:RequestMapping|GetMapping|PostMapping|PutMapping|DeleteMapping|PatchMapping))\b')
METHODS = {'GetMapping':'GET', 'PostMapping':'POST', 'PutMapping':'PUT',
           'DeleteMapping':'DELETE', 'PatchMapping':'PATCH'}
QUOTED = re.compile(r'"([^"\\\r\n]*)"')


def _arguments(source, masked, match):
    pos = match.end()
    while pos < len(source) and source[pos].isspace():pos += 1
    if pos >= len(source) or source[pos] != '(':
        return '', match.end()
    depth = 1; end = pos + 1
    while end < len(source) and depth:
        depth += (masked[end] == '(') - (masked[end] == ')'); end += 1
        if depth > 120:raise ValueError('java_annotation_depth_budget')
    return (source[pos+1:end-1], end) if depth == 0 else (None, len(source))


def _paths(arguments):
    if arguments is None:return None
    if not arguments.strip():return ['']
    named = re.search(r'(?:^|,)\s*(?:path|value)\s*=\s*', arguments)
    value = arguments[named.end():] if named else arguments.lstrip()
    if not named and not value.startswith(('"', '{')):
        # Only another recognized attribute means no path restriction.
        return [''] if re.match(r'(?:method|headers|params|produces|consumes)\s*=', value) else None
    if value.startswith('{'):
        end = value.find('}')
        if end < 0:return None
        selected = value[1:end]; tail = value[end+1:].lstrip()
    else:
        match = QUOTED.match(value)
        if not match:return None
        selected = match.group(); tail = value[match.end():].lstrip()
    if tail and not tail.startswith(','):return None
    values = [m.group(1) for m in QUOTED.finditer(selected)]
    rest = QUOTED.sub('', selected)
    if not values or len(values)>64 or rest.strip(' ,\t\r\n'):return None
    return values if all(ROUTE.fullmatch(v) and '..' not in v.split('/') and '//' not in v for v in values) else None


def java_route_facts(source, add, file_id, masked, core):
    caller_add = add
    def add(*args, **fields):
        fields['sourceAdapter'] = 'java-routes-1'
        return caller_add(*args, **fields)
    counts={'httpMappings':0,'mapperCalls':0,'viewReferences':0,'unresolved':0,
            'semanticComplete':False,'runtimeVerified':False}
    imported = set(re.findall(r'\bimport\s+(org\.springframework\.web\.bind\.annotation\.(?:\w+|\*))\s*;',masked))
    types=list(re.finditer(r'\b(?:class|interface|record|enum)\s+([A-Za-z_$][\w$]*)',masked))
    methods=list(core.JAVA_METHOD_RE.finditer(masked))
    mappings=[]
    for match in ANNOTATION.finditer(masked):
        name=match['name'].rsplit('.',1)[-1]
        supported=(match['name'].startswith('org.springframework.') or
            'org.springframework.web.bind.annotation.'+name in imported or
            'org.springframework.web.bind.annotation.*' in imported)
        if not supported or any(t.group(1)==name for t in types):continue
        arguments,end=_arguments(source,masked,match);paths=_paths(arguments)
        verbs=[METHODS[name]] if name in METHODS else sorted(set(re.findall(r'\bRequestMethod\.(GET|POST|PUT|DELETE|PATCH|HEAD|OPTIONS|TRACE)\b', arguments or ''))) or ['ANY']
        mappings.append((match,end,paths,verbs))
    prefix=['']; prefix_verbs=['ANY']; class_scope=len(types)==1
    if class_scope:
        before=[m for m in mappings if m[0].start()<types[0].start()]
        if len(before)==1:prefix=before[0][2];prefix_verbs=before[0][3]
        elif before:prefix=None
    view_handlers=[]
    rest_controller=bool(re.search(r'@(?:org\.springframework\.web\.bind\.annotation\.)?RestController\b',masked))
    for match,end,paths,verbs in mappings:
        if class_scope and match.start()<types[0].start():continue
        line=source.count('\n',0,match.start())+1
        owner=next((m for m in methods if m.start()<=match.start()<m.end()),None)
        composed=bool(class_scope and prefix is not None and paths is not None)
        if 'ANY' not in prefix_verbs:
            verbs=prefix_verbs if 'ANY' in verbs else sorted(set(prefix_verbs)&set(verbs))
            composed=composed and bool(verbs)
        targets=[('/'+p.strip('/')+'/'+q.strip('/')).replace('//','/') for p in prefix for q in paths] if composed else []
        if len(targets)>64:targets=[];composed=False
        if not targets:
            add('assertion','HTTP_MAPPING_UNRESOLVED',line,subject=file_id,predicate='HTTP_MAPPING_UNRESOLVED',
                resolution='unresolved',reason='dynamic_or_ambiguous_mapping_scope',
                limitations=['annotation_path_not_evaluated','no_runtime_route_binding'])
            counts['unresolved']+=1;continue
        for target in targets:
            target=target[:-1] if target.endswith('/') and len(target)>1 and paths==[''] else target
            row=add('framework',target,line,framework='Spring',operation='http_endpoint',
                routePath=target,httpMethods=verbs,handlerName=owner.group('name') if owner else None,
                handlerDeclarationLine=source.count('\n',0,owner.start())+1 if owner else None,
                resolution='declared_candidate',basis='import_bound_annotation_literal_composition',
                sourceRange={'charStart':match.start(),'charEnd':end},
                unmodeledConstraintKeys=sorted(set(re.findall(r'\b(headers|params|consumes|produces)\s*=',arguments or ''))),
                limitations=['annotation_configuration_not_effective_route_or_access_proof','runtime_dispatch_unknown'])
            counts['httpMappings']+=1
        if owner and owner.group('ending')=='{' and not rest_controller:
            annotations=masked[owner.start():owner.end()]
            if not re.search(r'@(?:[\w.]+\.)?ResponseBody\b',annotations):
                view_handlers.append((owner.end(),core._matching_java_brace(masked,owner.end()-1)))
    call=re.compile(r'\b(?P<receiver>[A-Za-z_$][\w$]*)\s*\.\s*(?P<operation>selectOne|selectList|selectMap|insert|update|delete)\s*\(')
    for match in call.finditer(masked):
        pos=match.end()
        while pos<len(source) and source[pos].isspace():pos+=1
        literal=QUOTED.match(source,pos)
        if not literal:continue
        name=literal.group(1);tail=masked[literal.end():].lstrip()
        if not NAME.fullmatch(name) or not tail.startswith((',',')')):continue
        add('assertion','MYBATIS_STATEMENT_CALL',source.count('\n',0,match.start())+1,
            subject=file_id,predicate='MYBATIS_STATEMENT_CALL',targetName=name,
            sourceReceiver=match['receiver'],sourceOperation=match['operation'],
            resolution='declared_candidate',basis='literal_statement_call_candidate',
            limitations=['receiver_type_and_database_binding_not_proven','unique_mapper_declaration_required'])
        counts['mapperCalls']+=1
    for match in re.finditer(r'\breturn\s+',masked):
        if not any(start<=match.start()<end for start,end in view_handlers):continue
        literal=QUOTED.match(source,match.end())
        if not literal or not masked[literal.end():].lstrip().startswith(';'):continue
        name=literal.group(1)
        if not ROUTE.fullmatch(name) or '${' in name or '..' in name.split('/'):continue
        add('assertion','JAVA_VIEW_CANDIDATE',source.count('\n',0,match.start())+1,
            subject=file_id,predicate='JAVA_VIEW_CANDIDATE',targetName=name,
            resolution='declared_candidate',basis='literal_return_value_candidate',
            limitations=['return_type_and_view_resolver_not_bound','literal_return_does_not_prove_rendering'])
        counts['viewReferences']+=1
    return counts
