"""Bounded UI declarations. No rendering, script execution or form values."""
from html.parser import HTMLParser
from pathlib import PurePosixPath
import re
from source_lexical import javascript_mask,LexicalError
from pipeline_sql_xml import parse_xml, XmlNode

NAME=re.compile(r'^[A-Za-z_$][\w$.-]{0,127}$')
ROUTE=re.compile(r'^[A-Za-z0-9_./:{}*~-]{1,512}$')
LITERAL=re.compile(r'''\s*(["'])([^"'\\\r\n]*)\1\s*''')


def _route(value):
    if not isinstance(value,str):return None
    if ':' in value:
        alias=re.fullmatch(r'([A-Za-z_][\w.-]*)::[A-Za-z0-9_./~-]+',value)
        if not alias or alias[1].lower() in {'javascript','vbscript','data','file','http','https','ftp'}:return None
    return value if isinstance(value,str) and ROUTE.fullmatch(value) and not value.lower().startswith(('//','/users/','/home/','/root/','/var/root/')) and '://' not in value and '..' not in value.split('/') and '$' not in value else None


def _script_blocks(source):
    try:projection,_=_template_projection(source)
    except LexicalError:projection=source
    opening=re.compile(r'<script\b',re.I);closing=re.compile(r'</script\s*>',re.I)
    cursor=0;count=0
    while True:
        match=opening.search(projection,cursor)
        if match is None:return
        count+=1
        if count>20000:raise LexicalError('script_block_budget')
        i=match.end();quote=None
        while i<len(projection):
            char=projection[i]
            if quote:
                if char==quote:quote=None
            elif char in '\"\x27':quote=char
            elif char=='>':break
            i+=1
        if i>=len(projection):return
        end=closing.search(projection,i+1)
        if end is None:return
        yield i+1,end.start(),source[match.start():i+1]
        cursor=end.end()


def _template_projection(source,max_depth=120):
    """Opaque template spans, preserving every original character/line offset.

    Both branch bodies remain conditional syntax candidates. No JSP/EL is
    evaluated and no replaced expression becomes a literal route value.
    """
    chars=list(source);regions=[];i=0
    tag=re.compile(r'</?[A-Za-z_][\w.-]*:[A-Za-z][\w.-]*\b')
    def blank(start,end,reason):
        regions.append((start,end,reason))
        if len(regions)>20000:raise LexicalError('template_region_budget')
        for pos in range(start,end):
            if chars[pos] not in '\r\n':chars[pos]=' '
    while i<len(source):
        if source.startswith(('${','#{'),i):
            start=i;i+=2;depth=1;quote=None
            while i<len(source) and depth:
                c=source[i]
                if quote:
                    if c=='\\':i+=2;continue
                    if c==quote:quote=None
                elif c in '\"\x27':quote=c
                elif c=='{':
                    depth+=1
                    if depth>max_depth:raise LexicalError('template_depth_budget')
                elif c=='}':depth-=1
                i+=1
            if depth:raise LexicalError('unterminated_template_expression')
            blank(start,i,'opaque_el_expression');continue
        match=tag.match(source,i) if source[i]=='<' else None
        if match:
            start=i;i=match.end();quote=None
            while i<len(source) and i-start<=8192:
                c=source[i]
                if quote:
                    if c==quote:quote=None
                elif c in '\"\x27':quote=c
                elif c=='>':i+=1;break
                i+=1
            else:raise LexicalError('unterminated_template_tag')
            blank(start,i,'conditional_template_tag');continue
        i+=1
    return ''.join(chars),regions


def analyze_ui_script(path,source,add,file_id,*,mixed_template=False,line_map=None):
    if line_map is not None and len(line_map)!=len(source)+1:raise LexicalError('script_source_line_map_invalid')
    def line_at(offset):return line_map[offset] if line_map is not None else source.count('\n',0,offset)+1
    projection,regions=_template_projection(source) if mixed_template else (source,[])
    masked=javascript_mask(projection)
    caller_add=add
    def add(*args,**fields):
        if regions:fields.update(conditional=True,projectionBasis='opaque_template_regions_original_lines')
        return caller_add(*args,**fields)
    for start,end,reason in regions:
        row=add('framework','UiTemplateScriptBoundary',line_at(start),subject=file_id,
            resolution='unresolved',reason=reason,expression='NOT_COLLECTED',runtimeVerified=False)
        row['span']['lineEnd']=line_at(end)
    result={'calls':0,'literalRoutes':0,'unresolved':0,'semanticComplete':False,'runtimeVerified':False}
    for match in re.finditer(r'\bfunction\s+([A-Za-z_$][\w$]*)|\b(?:this\.)?([A-Za-z_$][\w$]*)\s*=\s*function\b',masked):
        name=match.group(1) or match.group(2)
        add('symbol',name,line_at(match.start()),type='UiScriptHandler',
            qualifiedName=path+'#'+name,subject=file_id,resolution='lexical_declaration')
    for match in re.finditer(r'\binclude\s+',masked):
        literal=LITERAL.match(source[match.end():]);target=_route(literal.group(2)) if literal else None
        add('assertion','UI_RESOURCE_REFERENCE',line_at(match.start()),subject=file_id,
            predicate='UI_RESOURCE_REFERENCE',targetPath=target,resolution='literal_path_candidate' if target else 'unresolved')
    pattern=r'\bfetch\s*\(|\b(?:axios|\$|jQuery)\s*\.\s*(?:get|post|put|delete|ajax)\s*\(|\.\s*transaction\s*\('
    for match in re.finditer(pattern,masked):
        # Retain only a complete literal argument, never a concatenated prefix.
        after=source[match.end():match.end()+2048];literal=LITERAL.match(after)
        value=literal.group(2) if literal else None
        tail=after[literal.end():].lstrip() if literal else ''
        resolved=bool(literal and tail.startswith((',',')')))
        operation='nexacro_transaction' if 'transaction' in match.group() else 'http_client_call'
        if operation=='nexacro_transaction':
            # first argument is service ID, second is URL; neither proves a
            # deployed service endpoint or actual transaction execution.
            second=LITERAL.match(tail[1:]) if resolved and tail.startswith(',') else None
            value=second.group(2) if second else None
            resolved=bool(second and tail[1:][second.end():].lstrip().startswith((',',')')))
        route=_route(value) if resolved else None
        line=line_at(match.start())
        add('framework','UiRequestCandidate',line,framework='UI',operation=operation,subject=file_id,
            targetPath=route,resolution='literal_path_candidate' if route else 'unresolved',
            runtimeVerified=False,limitations=['base_url_environment_and_dispatch_unresolved'])
        result['calls']+=1;result['literalRoutes']+=bool(route);result['unresolved']+=not bool(route)
    # $.ajax({url: ...}) object property, bound to an actual lexical call.
    for match in re.finditer(r'(?:\$|jQuery)\s*\.\s*ajax\s*\(\s*\{',masked):
        start=match.end();end=masked.find('}',start)
        if end<0 or end-start>4096:continue
        key=re.search(r'\burl\s*:',masked[start:end])
        if not key:continue
        left=start+key.end();literal=LITERAL.match(source[left:end])
        route=None
        if literal and source[left:end][literal.end():].lstrip().startswith((',', '}')):
            route=_route(literal.group(2))
        elif literal and not source[left:end][literal.end():].strip():route=_route(literal.group(2))
        add('framework','UiRequestCandidate',line_at(left),subject=file_id,
            framework='UI',operation='ajax_url',targetPath=route,
            resolution='literal_path_candidate' if route else 'unresolved',runtimeVerified=False)
        result['calls']+=1;result['literalRoutes']+=bool(route);result['unresolved']+=not bool(route)
    return result


class _Html(HTMLParser):
    def __init__(self,add,file_id,max_nodes,max_depth):
        super().__init__(convert_charrefs=True)
        self.add,self.file_id=add,file_id;self.max_nodes,self.max_depth=max_nodes,max_depth
        self.nodes=0;self.stack=[];self.counts={'forms':0,'fields':0,'references':0,'events':0,'dynamic':0}
        self.active_form=None
    def handle_starttag(self,tag,attrs):
        self.nodes+=1
        if self.nodes>self.max_nodes or len(self.stack)>self.max_depth:raise ValueError('ui_node_or_depth_budget')
        fields=dict(attrs);line=self.getpos()[0]
        if tag not in {'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}:self.stack.append(tag)
        if tag=='form':
            target=_route(fields.get('action'));method=(fields.get('method') or 'GET').upper()
            row=self.add('symbol',fields.get('id') if NAME.fullmatch(fields.get('id','')) else 'Form',line,
                type='UiForm',subject=self.file_id,targetPath=target,httpMethod=method if method in {'GET','POST'} else 'UNKNOWN',
                resolution='literal_path_candidate' if target else 'unresolved',runtimeVerified=False)
            self.active_form=row['id'];self.counts['forms']+=1
        if tag in {'input','select','textarea','button'}:
            name=fields.get('name') or fields.get('id')
            if name and NAME.fullmatch(name):
                self.add('symbol',name,line,type='UiField',subject=self.active_form or self.file_id,
                    elementType=tag,inputType=fields.get('type') if NAME.fullmatch(fields.get('type','')) else 'UNKNOWN',
                    value='NOT_COLLECTED',bindingVerified=False);self.counts['fields']+=1
        for key in ('src','href','page','file'):
            if key not in fields:continue
            value=_route(fields[key]);self.counts['references']+=1
            self.add('assertion','UI_RESOURCE_REFERENCE',line,subject=self.file_id,predicate='UI_RESOURCE_REFERENCE',
                elementType=tag,attribute=key,targetPath=value,resolution='literal_path_candidate' if value else 'unresolved')
        for key,value in fields.items():
            if key.startswith('on'):
                handler=re.fullmatch(r'\s*(?:return\s+)?([A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)*)\s*\([^;]*\)\s*;?\s*',value or '')
                self.add('assertion','UI_EVENT_HANDLER',line,subject=self.file_id,predicate='UI_EVENT_HANDLER',
                    eventName=key if NAME.fullmatch(key) else 'UNKNOWN',handlerName=handler.group(1) if handler else None,
                    resolution='identifier_candidate' if handler else 'unresolved',runtimeVerified=False)
                self.counts['events']+=1
        if ':' in tag:
            self.add('framework','JspDynamicBoundary',line,subject=self.file_id,operation=tag,
                resolution='unresolved',expression='NOT_COLLECTED',runtimeVerified=False);self.counts['dynamic']+=1
    def handle_startendtag(self,tag,attrs):
        before=len(self.stack);self.handle_starttag(tag,attrs)
        if len(self.stack)>before:self.stack.pop()
    def handle_endtag(self,tag):
        if tag in self.stack:self.stack=self.stack[:len(self.stack)-self.stack[::-1].index(tag)-1]
        if tag=='form':self.active_form=None


def analyze_ui(path,source,digest,add,file_id,*,max_nodes=20000,max_depth=120):
    suffix=PurePosixPath(path).suffix.lower()
    result={'semanticComplete':False,'runtimeVerified':False,'valuesCollected':False,
            'instructionAuthority':'none','sourceDigest':digest}
    if suffix in {'.xfdl','.xadl','.tld','.xjs'}:
        root,info=parse_xml(source,max_nodes,max_depth)
        result.update(xml=info,components=0,datasets=0,columns=0,bindings=0,events=0,scriptBlocks=0,unresolvedScriptBlocks=0)
        pending=[(root,file_id)];datasets={}
        while pending:
            node,parent=pending.pop();attrs=node.attrs;identity=attrs.get('id') or attrs.get('name')
            current=parent
            if node.tag=='Dataset' and identity and NAME.fullmatch(identity):
                row=add('symbol',identity,node.line,type='UiDataset',subject=parent,resolution='declared')
                current=row['id'];datasets[identity]=current;result['datasets']+=1
            elif node.tag=='Column' and identity and NAME.fullmatch(identity):
                row=add('symbol',identity,node.line,type='UiDatasetColumn',subject=parent,
                    declaredType=attrs.get('type') if NAME.fullmatch(attrs.get('type','')) else 'UNKNOWN',
                    declaredSize=int(attrs['size']) if re.fullmatch(r'\d{1,8}',attrs.get('size','')) else None,
                    value='NOT_COLLECTED');result['columns']+=1
            elif node.tag=='BindItem':
                add('assertion','UI_DATASET_BINDING',node.line,subject=file_id,predicate='UI_DATASET_BINDING',
                    declaredBindings={k:v for k,v in attrs.items() if k in {'datasetid','columnid','compid','propid'} and NAME.fullmatch(v)},
                    resolution='declared_candidate',runtimeVerified=False);result['bindings']+=1
            elif identity and NAME.fullmatch(identity) and node.tag not in {'Row','Cell','ColumnInfo'}:
                row=add('symbol',identity,node.line,type='UiComponent',subject=parent,componentType=node.tag,
                    resolution='declared');current=row['id'];result['components']+=1
            for key,value in attrs.items():
                if key.startswith('on'):
                    add('assertion','UI_EVENT_HANDLER',node.line,subject=current,predicate='UI_EVENT_HANDLER',
                        eventName=key,handlerName=value if NAME.fullmatch(value) else None,
                        resolution='identifier_candidate' if NAME.fullmatch(value) else 'unresolved');result['events']+=1
                if key in {'url','src'}:
                    target=_route(value)
                    add('assertion','UI_RESOURCE_REFERENCE',node.line,subject=current,predicate='UI_RESOURCE_REFERENCE',
                        targetPath=target,resolution='literal_path_candidate' if target else 'unresolved')
            if node.tag=='Script':
                # Character-data callbacks carry original CDATA/entity lines.
                chunks=[item for item in node.content if isinstance(item,tuple)]
                if chunks:
                    result['scriptBlocks']+=1
                    script=''.join(c[0] for c in chunks);mapping=[]
                    for text,line in chunks:
                        for char in text:
                            mapping.append(line);line+=(char=='\n')
                    mapping.append(node.end_line)
                    try:analyze_ui_script(path,script,add,file_id,line_map=mapping)
                    except LexicalError:
                        result['unresolvedScriptBlocks']+=1
                        add('framework','UiScriptBoundary',chunks[0][1],subject=file_id,resolution='unresolved',
                            reason='unsupported_embedded_script_lexical_context',callDenominator='UNKNOWN')
            if suffix=='.tld' and node.tag in {'tag','function'}:
                children={c.tag: ''.join(v[0] for v in c.content if isinstance(v,tuple)).strip()
                          for c in node.content if isinstance(c,XmlNode)}
                name=children.get('name')
                if name and NAME.fullmatch(name):
                    add('symbol',name,node.line,type='JspTagDeclaration',subject=file_id,
                        declaredClass=children.get('tag-class') if NAME.fullmatch(children.get('tag-class','')) else None,
                        resolution='declared_candidate')
            pending.extend((child,current) for child in reversed(node.content) if isinstance(child,XmlNode))
        return result
    # JSP comments, directives and scriptlets are never fed as HTML or scripts.
    chars=list(source)
    def blank(start,end):
        for pos in range(start,end):
            if chars[pos] not in '\r\n':chars[pos]=' '
    for match in re.finditer(r'<%--.*?--%>|<!--.*?-->',source,re.S):blank(match.start(),match.end())
    visible=''.join(chars)
    for match in re.finditer(r'<%@\s*(include|taglib)\b(.*?)%>',visible,re.S):
        attr='file' if match.group(1)=='include' else 'tagdir'
        found=re.search(r'\b'+attr+r'\s*=\s*(["\'])(.*?)\1',match.group(2),re.S)
        target=_route(found.group(2)) if found else None
        add('assertion','JSP_DIRECTIVE_REFERENCE',source.count('\n',0,match.start())+1,subject=file_id,
            predicate='JSP_DIRECTIVE_REFERENCE',directive=match.group(1),targetPath=target,
            resolution='literal_path_candidate' if target else 'unresolved')
    for match in re.finditer(r'<%.*?%>',visible,re.S):
        if not visible.startswith('<%@',match.start()):
            add('framework','JspScriptletBoundary',source.count('\n',0,match.start())+1,subject=file_id,
                resolution='unresolved',expression='NOT_COLLECTED')
        blank(match.start(),match.end())
    visible=''.join(chars)
    for match in re.finditer(r'[$#]\{',visible):
        add('framework','UiDynamicExpression',source.count('\n',0,match.start())+1,subject=file_id,
            resolution='unresolved',expression='NOT_COLLECTED')
    parser=_Html(add,file_id,max_nodes,max_depth);parser.feed(visible);parser.close()
    result.update(parser.counts,syntax='tolerant_html_declared_subset',xmlWellFormed='NOT_ASSERTED')
    result.update(scriptBlocks=0,unresolvedScriptBlocks=0)
    # Script opening/closing positions survive the earlier opaque JSP masking.
    for start,end,opening in _script_blocks(visible):
        content=visible[start:end]
        if content.strip():
            result['scriptBlocks']+=1
            script_type=re.search(r'\btype\s*=\s*([\"\x27])([^\"\x27]*)\1',opening,re.I)
            if script_type and script_type[2].strip().lower() not in {'text/javascript','application/javascript','module',''}:
                add('framework','UiClientTemplate',source.count('\n',0,start)+1,subject=file_id,
                    resolution='unresolved',body='NOT_COLLECTED',reason='non_javascript_script_type')
                result['unresolvedScriptBlocks']+=1;continue
            try:analyze_ui_script(path,'\n'*source.count('\n',0,start)+content,add,file_id,mixed_template=True)
            except LexicalError:
                result['unresolvedScriptBlocks']+=1
                add('framework','UiScriptBoundary',source.count('\n',0,start)+1,subject=file_id,
                    resolution='unresolved',reason='mixed_template_script_lexical_context',callDenominator='UNKNOWN')
    return result
