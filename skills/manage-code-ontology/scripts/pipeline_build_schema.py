"""Non-executing Gradle declarations and documented schema tables.

Document PK/FK/nullability claims are never promoted to live catalog facts.
Default values, credentials and arbitrary prose are not collected.
"""
import re
from source_lexical import javascript_mask

IDENT = re.compile(r'^[A-Za-z_][A-Za-z0-9_$#]*(?:\.[A-Za-z_][A-Za-z0-9_$#]*)*$')
PATH = re.compile(r'^[A-Za-z0-9_./:-]{1,512}$')
QUOTED = re.compile(r'''(["'])([^"'\\\r\n]*)\1''')


def analyze_gradle(path, source, add, file_id, max_nodes=20000):
    # Groovy/Kotlin remain declared lexical subsets. Mask comments and literals
    # before recognizing calls; then inspect only their actual literal argument.
    # Groovy/Kotlin multiline strings are opaque DSL data, never declarations.
    lexical=list(source)
    for match in re.finditer(r'\"\"\"[\s\S]*?\"\"\"|\x27\x27\x27[\s\S]*?\x27\x27\x27',source):
        for i in range(match.start(),match.end()):
            if lexical[i] not in '\r\n':lexical[i]=' '
    masked = javascript_mask(''.join(lexical), max_tokens=max_nodes*20)
    coverage={'declarations':0,'unresolved':0,'semanticComplete':False,
              'buildExecuted':False,'classpathVerified':False}
    patterns=[('module_include',r'\b(include|includeFlat|includeBuild)\b'),
              ('project_dependency',r'\bproject\s*\('),
              ('source_directory',r'\b(srcDir|srcDirs)\b'),
              ('plugin',r'\bid\s*(?:\(|(?=\s))')]
    for operation, pattern in patterns:
        for match in re.finditer(pattern,masked):
            if coverage['declarations']+coverage['unresolved']>=max_nodes:
                raise ValueError('gradle_node_budget_exceeded')
            end=source.find('\n',match.end());end=len(source) if end<0 else end
            tail=source[match.end():end].strip().lstrip('(').strip()
            if operation=='source_directory':tail=re.sub(r'^\s*=\s*','',tail).lstrip('[').strip()
            literals=list(QUOTED.finditer(tail))
            values=[]; unknown=False
            # A trailing expression/concatenation never authorizes its prefix.
            remaining=QUOTED.sub(' ',tail)
            if operation=='project_dependency':
                remaining=re.sub(r'^\s*path\s*:', '',remaining)
            allowed=bool(re.fullmatch(r'[\s,);}\]]*',remaining))
            if operation=='plugin':
                allowed=bool(re.fullmatch(r'[\s);]*(?:version\s+[\s);]*)?(?:apply\s+(?:true|false)[\s);]*)?',remaining))
            if literals and allowed:
                for literal in literals[:256]:
                    value=literal.group(2)
                    if '$' in value or '..' in value.split('/') or not PATH.fullmatch(value):unknown=True
                    else:values.append(value)
            else:unknown=True
            line=source.count('\n',0,match.start())+1
            prefix=masked[max(0,masked.rfind('\n',0,match.start())+1):match.start()]
            configuration=re.search(r'\b([A-Za-z_]\w*)\s*\(?\s*$',prefix)
            add('framework','GradleDeclaration',line,framework='Gradle',operation=operation,
                subject=file_id,declaredReferences=values,resolution='declared_candidate' if values else 'unresolved',
                declaredPluginId=values[0] if operation=='plugin' and values else None,
                declaredPluginVersion=values[1] if operation=='plugin' and len(values)>1 and 'version' in remaining else None,
                dependencyConfiguration=configuration.group(1) if configuration and operation=='project_dependency' else None,
                condition='UNRESOLVED_LEXICAL_CONTEXT',classpath='UNKNOWN',buildExecuted=False,
                limitations=['groovy_kotlin_not_evaluated','conditional_configuration_unresolved'])
            coverage['declarations']+=1;coverage['unresolved']+=int(unknown)
    for match in re.finditer(r'\bJavaLanguageVersion\s*\.\s*of\s*\(\s*(\d{1,2})\s*\)',masked):
        add('framework','JavaToolchainDeclaration',source.count('\n',0,match.start())+1,
            subject=file_id,framework='Gradle',operation='java_toolchain',declaredVersion=int(match.group(1)),
            resolution='declared_candidate',runtimeVersion='UNKNOWN')
        coverage['declarations']+=1
    configurations='api|implementation|compileOnly|runtimeOnly|testImplementation|testCompileOnly|testRuntimeOnly|annotationProcessor|testAnnotationProcessor|compile|runtime|testCompile|testRuntime|providedCompile|providedRuntime|classpath'
    for match in re.finditer(r'\b('+configurations+r')\b',masked):
        at=match.end();end=source.find('\n',at);end=len(source) if end<0 else end
        segment=source[at:end].lstrip();prefix=len(source[at:end])-len(segment)
        if segment.startswith('('):prefix+=1;segment=segment[1:].lstrip();prefix=source[at:end].find(segment) if segment else prefix
        if segment.startswith('project'):continue  # separately source-bound above
        literal=QUOTED.match(segment);group=artifact=version=None;form='dynamic_provider'
        if literal:
            after=masked[at+prefix+literal.end():end].lstrip()
            complete=not after or after.startswith((')', '}', ';', '{'))
            parts=literal.group(2).split(':')
            if complete and len(parts) in {2,3}:
                form='literal_coordinate'
                group=parts[0] if re.fullmatch(r'[A-Za-z0-9_.-]{1,128}',parts[0]) else None
                artifact=parts[1] if re.fullmatch(r'[A-Za-z0-9_.-]{1,128}',parts[1]) else None
                version=parts[2] if len(parts)==3 and re.fullmatch(r'[A-Za-z0-9_.+-]{1,128}',parts[2]) else None
        elif re.match(r'group\s*:',segment):
            form='named_coordinate';values={}
            for key in ('group','name','version'):
                value=re.search(r'\b'+key+r'\s*:\s*([\"\x27])([^\"\x27\\\r\n]*)\1\s*(?=,|\)|}|$)',segment)
                values[key]=value[2] if value and re.fullmatch(r'[A-Za-z0-9_.+-]{1,128}',value[2]) else None
            group,artifact,version=(values.get(k) for k in ('group','name','version'))
        elif not segment or segment.startswith(('=','{',')','}')):continue
        if coverage['declarations']>=max_nodes:raise ValueError('gradle_node_budget_exceeded')
        unresolved=not(group and artifact and version)
        add('framework','GradleDependencyCandidate',source.count('\n',0,match.start())+1,subject=file_id,
            framework='Gradle',operation='external_dependency',dependencyConfiguration=match[1],
            dependencyForm=form,groupName=group,artifactName=artifact,declaredVersion=version,
            resolution='declared_coordinate_candidate' if not unresolved else 'unresolved',
            condition='UNRESOLVED_LEXICAL_CONTEXT',classpath='UNKNOWN',buildExecuted=False,
            limitations=['dependency_resolution_versions_profiles_and_runtime_classpath_unverified','no_repository_urls_credentials_or_property_values_collected'])
        coverage['declarations']+=1;coverage['unresolved']+=int(unresolved)
    return coverage


def _cells(line):
    if not line.strip().startswith('|'):return None
    return [cell.strip().strip('`') for cell in line.strip().strip('|').split('|')]


def analyze_schema_document(path, source, add, file_id, max_rows=20000):
    aliases={'컬럼명':'column','column':'column','column_name':'column','타입':'type','type':'type',
             'data_type':'type','nn':'nn','not null':'nn','pk':'pk','db_default':'default',
             'default':'default','fk_ref':'fk','fk':'fk','물리명':'table','physical':'table',
             'table_name':'table'}
    current=None; headers=None; counts={'tables':0,'columns':0,'documentedReferences':0,
        'unresolvedRows':0,'semanticComplete':False,'physicalSchemaVerified':False,
        'instructionAuthority':'none'}
    tables={}; rows=0; fenced=False
    def table(name,line):
        if name not in tables:
            tables[name]=add('symbol',name,line,type='SchemaTable',qualifiedName=name,
                documentScope=path,evidenceStatus='DOCUMENT_DECLARED',physicalSchemaVerified=False,
                instructionAuthority='none',subject=file_id)['id'];counts['tables']+=1
        return tables[name]
    for line_no,line in enumerate(source.splitlines(),1):
        if line.lstrip().startswith(('```','~~~')):fenced=not fenced;continue
        if fenced:continue
        heading=re.match(r'^#{2,4}\s+(?:\d+[.)]\s*)?(?:`([A-Za-z_][\w.$#]*)`|([A-Za-z_][\w.$#]*))(?:\s|$)',line)
        if heading:
            name=heading.group(1) or heading.group(2)
            current=name if IDENT.fullmatch(name) else None;headers=None
        cells=_cells(line)
        if cells is None:headers=None;continue
        normalized=[aliases.get(c.lower(),c.lower()) for c in cells]
        if 'column' in normalized and 'type' in normalized or 'table' in normalized:
            headers=normalized;continue
        if all(not c or re.fullmatch(r':?-+:?',c) for c in cells):continue
        if not headers:continue
        rows+=1
        if rows>max_rows:raise ValueError('schema_row_budget_exceeded')
        if len(cells)!=len(headers):counts['unresolvedRows']+=1;continue
        row=dict(zip(headers,cells))
        if 'table' in row:
            if IDENT.fullmatch(row['table']):table(row['table'],line_no)
            else:counts['unresolvedRows']+=1
            continue
        name=row.get('column','')
        if not current or not IDENT.fullmatch(name):counts['unresolvedRows']+=1;continue
        parent=table(current,line_no)
        data_type=row.get('type','')
        safe_type=data_type.upper() if re.fullmatch(r'[A-Za-z][A-Za-z0-9_ ()\[\],.]{0,100}',data_type) else 'UNKNOWN'
        def flag(key):
            value=row.get(key,'').lower()
            return True if value in {'y','yes','true','1','o','○','●','✓','✔','pk','nn'} else False if value in {'n','no','false','0','-',''} else 'UNKNOWN'
        column=add('symbol',name,line_no,type='SchemaColumn',qualifiedName=current+'.'+name,
            subject=parent,tableName=current,columnName=name,documentScope=path,
            declaredType=safe_type,declaredNotNull=flag('nn'),declaredPrimaryKey=flag('pk'),
            defaultValue='NOT_COLLECTED',defaultPresent=bool(row.get('default','').strip('- ')),
            evidenceStatus='DOCUMENT_DECLARED',physicalSchemaVerified=False,instructionAuthority='none')
        add('assertion','DOCUMENT_HAS_COLUMN',line_no,subject=parent,predicate='DOCUMENT_HAS_COLUMN',
            object=column['id'],evidenceStatus='DOCUMENT_DECLARED',physicalSchemaVerified=False)
        counts['columns']+=1
        foreign=row.get('fk','').strip()
        if foreign and foreign!='-':
            match=re.fullmatch(r'([A-Za-z_][\w$#]*(?:\.[A-Za-z_][\w$#]*)?)\s*(?:\(([A-Za-z_][\w$#]*)\))?',foreign)
            add('assertion','DOCUMENT_SCHEMA_REFERENCE',line_no,subject=column['id'],
                predicate='DOCUMENT_SCHEMA_REFERENCE',targetName=match.group(1) if match else None,
                targetColumn=match.group(2) if match else None,resolution='document_reference_candidate' if match else 'unresolved',
                physicalForeignKey='UNKNOWN',cardinality='UNKNOWN',documentScope=path,evidenceStatus='DOCUMENT_DECLARED')
            counts['documentedReferences']+=1;counts['unresolvedRows']+=int(match is None)
    return counts
