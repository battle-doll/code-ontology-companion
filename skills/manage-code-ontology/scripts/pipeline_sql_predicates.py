"""Ordered predicate syntax for AI evidence; not an executable SQL policy IR."""


def predicate_candidates(tokens, add, subject, *, conditional=False, max_tokens=512):
    depth=0; depths=[]
    for token in tokens:
        depths.append(depth)
        depth+=(token.value=='(')-(token.value==')')
    count=omitted=0
    stop={'WHERE','ON','JOIN','LEFT','RIGHT','INNER','OUTER','CROSS','GROUP','ORDER',
          'HAVING','UNION','INTERSECT','EXCEPT','RETURNING','CONNECT','START'}
    for i,token in enumerate(tokens):
        if token.kind!='word' or token.value.upper() not in {'WHERE','HAVING','WHEN','ON'}:continue
        clause=token.value.upper();end=i+1
        while end<len(tokens):
            other=tokens[end];word=other.value.upper() if other.kind=='word' else ''
            if depths[end]<depths[i] or other.value==';':break
            if depths[end]==depths[i] and ((clause=='WHEN' and word=='THEN') or word in stop):break
            end+=1
        selected=tokens[i+1:end]
        if not selected:continue
        wire=[]
        for part in selected[:max_tokens]:
            if part.kind=='literal':wire.append({'kind':'opaque_literal','value':'UNKNOWN'})
            elif part.kind=='dynamic':wire.append({'kind':'unresolved_parameter','value':part.value})
            elif part.kind in {'word','quoted'}:
                wire.append({'kind':'identifier_or_keyword','name':part.value})
            elif part.value.isdigit():wire.append({'kind':'opaque_numeric_literal','value':'UNKNOWN'})
            elif part.value in {'(',')','.',',','=','<','>','!','+','-','*','/','%','|','&',':','?','[',']'}:
                wire.append({'kind':'operator_or_delimiter','value':part.value})
            else:wire.append({'kind':'unsupported_token','value':'UNKNOWN'})
        missing=max(0,len(selected)-max_tokens);omitted+=missing
        row=add('framework','SqlPredicateCandidate',token.line,framework='SQL',
            operation='sql_guard_fragment',clause=clause,ownerStatementId=subject,
            expressionTokens=wire,originalTokenCount=len(selected),omittedTokenCount=missing,
            literalValues='NOT_COLLECTED',resolution='unresolved' if missing else 'declared_candidate',
            basis='ordered_lexical_predicate_fragment',conditional=conditional,
            interpretation='SYNTAX_ONLY',schemaTruthVerified=False,executionObserved=False,
            limitations=['fragment_not_complete_effective_sql','no_condition_evaluation_or_business_approval',
                         'units_types_config_values_and_opaque_literals_unresolved'])
        row['span']['lineEnd']=selected[-1].line;count+=1
    return {'predicateFragments':count,'omittedPredicateTokens':omitted,
            'predicateSemanticsComplete':False}
