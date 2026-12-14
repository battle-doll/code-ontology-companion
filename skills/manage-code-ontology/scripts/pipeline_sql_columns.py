"""Conservative flat-query column/join candidates, not database constraints."""
from collections import defaultdict

RESERVED = frozenset(('WHERE JOIN LEFT RIGHT FULL INNER OUTER CROSS ON USING SET '
    'VALUES SELECT FROM GROUP ORDER HAVING UNION INTERSECT EXCEPT RETURNING '
    'CONNECT START WHEN THEN ELSE END AND OR FOR WITH LIMIT OFFSET FETCH').split())


def column_candidates(tokens, relations, add, subject, *, conditional=False):
    aliases = defaultdict(set)
    relation_tokens = set()
    scopes, parents, statement, block, next_block = [], [], 0, 0, 0
    for i, token in enumerate(tokens):
        scopes.append((statement, block))
        if token.value == '(':
            parents.append(block)
            if i+1 < len(tokens) and tokens[i+1].value.upper() in {'SELECT', 'WITH'}:
                next_block += 1
                block = next_block
        elif token.value == ')':
            block = parents.pop() if parents else block
        elif token.value == ';' and not parents:
            statement += 1

    def key(token):
        return ('quoted', token.value) if token.kind == 'quoted' else ('word', token.value.casefold())

    for name, first, end in relations:
        scope = scopes[first]
        relation_tokens.update(range(first, end))
        j = end
        if j < len(tokens) and tokens[j].value.upper() == 'AS':
            j += 1
        if j < len(tokens) and tokens[j].kind in {'word', 'quoted'} and tokens[j].value.upper() not in RESERVED:
            alias = tokens[j]
        else:
            alias = tokens[end - 1]
        aliases[(scope, key(alias))].add(name)

    clauses={};conditions=[];case_contexts=defaultdict(list)
    for i,token in enumerate(tokens):
        word=token.value.upper() if token.kind=='word' else ''
        if word=='CASE':case_contexts[scopes[i]].append(clauses.get(scopes[i]))
        elif word=='END' and case_contexts[scopes[i]]:clauses[scopes[i]]=case_contexts[scopes[i]].pop()
        elif word in {'SELECT','FROM','WHERE','ON','HAVING','WHEN','THEN','ELSE','SET','VALUES','RETURNING'}:
            clauses[scopes[i]]=word
        conditions.append(clauses.get(scopes[i]))
    qualified = {}
    columns = joins = unresolved = 0
    for i in range(len(tokens) - 2):
        left, dot, right = tokens[i:i+3]
        if (left.kind not in {'word', 'quoted'} or dot.value != '.'
                or right.kind not in {'word', 'quoted'} or any(n in relation_tokens for n in range(i, i+3))
                or (i and tokens[i-1].value == '.') or (i+3 < len(tokens) and tokens[i+3].value == '.')):
            continue
        targets = aliases.get((scopes[i], key(left)), set())
        table = next(iter(targets)) if len(targets) == 1 else None
        row = add('assertion', 'SQL_COLUMN_REFERENCE', left.line,
            subject=subject, predicate='SQL_COLUMN_REFERENCE',
            targetName=table + '.' + right.value if table else None,
            columnName=right.value, tableName=table, qualifier=left.value,
            resolution='static_candidate' if table else 'ambiguous' if len(targets) > 1 else 'unresolved',
            conditional=conditional, basis='flat_query_qualified_column_candidate',
            limitations=['column_presence_type_nullability_and_keys_not_proven',
                         'derived_tables_ctes_correlated_dynamic_and_cross_fragment_aliases_not_bound'])
        qualified[i] = (row, table, right.value)
        columns += 1
        unresolved += table is None
    for i, (left, lt, lc) in qualified.items():
        other = qualified.get(i+4)
        if (i+3 >= len(tokens) or tokens[i+3].value != '=' or other is None
                or not lt or not other[1] or scopes[i] != scopes[i+4] or conditions[i] not in {'ON','WHERE','HAVING','WHEN'}):
            continue
        right, rt, rc = other
        add('assertion', 'SQL_JOIN_CANDIDATE', tokens[i].line,
            subject=subject, predicate='SQL_JOIN_CANDIDATE',
            targetName=rt, leftTable=lt, leftColumn=lc, rightTable=rt, rightColumn=rc,
            columnEvidenceIds=[left['id'], right['id']], resolution='static_candidate',
            conditional=conditional or conditions[i]=='WHEN', basis='flat_query_equality_predicate',
            physicalForeignKey='UNKNOWN', cardinality='UNKNOWN',
            limitations=['query_equality_not_declared_or_enforced_foreign_key',
                         'runtime_schema_database_identity_and_rows_unknown'])
        joins += 1
    writes=0
    def write_column(token,table,role):
        nonlocal writes
        add('assertion','SQL_COLUMN_REFERENCE',token.line,subject=subject,predicate='SQL_COLUMN_REFERENCE',
            targetName=table+'.'+token.value,columnName=token.value,tableName=table,qualifier=None,
            resolution='static_candidate',conditional=conditional,basis='literal_write_column_syntax',syntaxRole=role,
            physicalSchemaVerified=False,limitations=['source_column_reference_not_live_schema_presence_type_nullability_or_key'])
        writes+=1
    for table,first,end in relations:
        if table is None:
            continue
        before=[t.value.upper() for t in tokens[max(0,first-4):first] if t.kind=='word']
        if before and before[-1]=='INTO' and any(t in {'INSERT','REPLACE'} for t in before[:-1]) and end<len(tokens) and tokens[end].value=='(':
            at=end+1;selected=[];expect=True
            while at<len(tokens):
                token=tokens[at]
                if token.value==')' and not expect:break
                if expect and token.kind in {'word','quoted'} and (token.kind=='quoted' or token.value.upper() not in RESERVED):
                    selected.append(token);expect=False
                elif not expect and token.value==',':expect=True
                else:selected=[];break
                at+=1
            if selected and at<len(tokens) and tokens[at].value==')':
                for token in selected:write_column(token,table,'insert_column_list')
        if before and before[-1]=='UPDATE':
            at=end
            if at<len(tokens) and tokens[at].value.upper()=='AS':at+=1
            if at<len(tokens) and tokens[at].kind in {'word','quoted'} and tokens[at].value.upper() not in RESERVED:at+=1
            if at>=len(tokens) or tokens[at].value.upper()!='SET':continue
            at+=1;depth=0;expect=True
            while at<len(tokens):
                token=tokens[at];upper=token.value.upper()
                if depth==0 and (token.value==';' or token.kind=='word' and upper in {'WHERE','FROM','RETURNING','ORDER','LIMIT'}):break
                if expect:
                    if (token.kind in {'word','quoted'} and (token.kind=='quoted' or upper not in RESERVED)
                            and at+1<len(tokens) and tokens[at+1].value=='='):
                        write_column(token,table,'update_assignment_target')
                    expect=False
                depth+=(token.value=='(')-(token.value==')')
                if token.value==',' and depth==0:expect=True
                at+=1
    return {'columnReferenceCandidates': columns+writes, 'unqualifiedWriteColumnCandidates':writes, 'unresolvedColumnSites': unresolved,
            'joinRelationCandidates': joins, 'physicalSchemaVerified': False}
