"""Declared configuration/API/view references. Values and endpoints stay private."""
import re

IDENT = re.compile(r'^[A-Za-z_$][\w$./:#*-]{0,511}$')
PATH = re.compile(r'^(?:(?:classpath\*?:)?/?)[A-Za-z0-9_./*?{}-]{1,511}$')


def configuration_facts(root, add, file_id):
    counts = {'declarations': 0, 'references': 0, 'unresolved': 0,
              'semanticComplete': False, 'runtimeVerified': False}
    local, pending = {}, []

    def valid(value, path=False):
        return bool(isinstance(value, str) and (PATH if path else IDENT).fullmatch(value)
                    and '..' not in value.split('/') and not any(x in value for x in ('${', '#{', '://', '//')))

    def declare(kind, name, node, **fields):
        if not valid(name):
            counts['unresolved'] += 1
            return None
        row = add('framework', name, node.line, framework=kind, operation='declaration',
            declarationKind=kind, resolution='declared_candidate', **fields)
        row['span']['lineEnd'] = node.end_line
        local.setdefault((kind, name), []).append(row)
        counts['declarations'] += 1
        return row['id']

    def reference(owner, predicate, value, node, *, path=False, target_kind=None):
        good = valid(value, path)
        row = add('assertion', predicate, node.line, subject=owner or file_id,
            predicate=predicate, targetName=value if good else None,
            resolution='declared_candidate' if good else 'unresolved',
            basis='explicit_configuration_attribute',
            limitations=['configuration_not_effective_execution_association', 'environment_values_and_external_resources_not_loaded'])
        if not good:
            row['reason'] = 'dynamic_missing_or_unsupported_reference'
            counts['unresolved'] += 1
        if target_kind and good:
            pending.append((row, target_kind, value))
        counts['references'] += 1

    if root.tag == 'sqlMap':
        # iBATIS 2 uses different statement syntax and binding semantics.
        # Stay at the declaration boundary, without interpreting SQL bodies.
        counts.update(framework='iBATIS', statementBodiesAnalyzed=False)
        for child in root.content:
            if getattr(child, 'tag', None) in {
                    'statement', 'select', 'insert', 'update', 'delete', 'procedure',
                    'sql', 'parameterMap', 'resultMap', 'cacheModel'}:
                declare('IBatisDeclaration', child.attrs.get('id'), child, element=child.tag)
        return counts
    if root.tag == 'suppressions':
        counts.update(framework='Checkstyle', structureOnly=True)
        return counts

    stack = [(root, file_id)]
    while stack:
        node, owner = stack.pop()
        tag, attrs = node.tag, node.attrs
        if tag == 'bean':
            name = attrs.get('id') or attrs.get('name') or attrs.get('class', '')
            owner = declare('SpringBean', name, node) or owner
            if 'class' in attrs:
                reference(owner, 'CONFIG_CLASS_REFERENCE', attrs['class'], node)
        elif tag == 'ref' and 'bean' in attrs:
            reference(owner, 'CONFIG_BEAN_REFERENCE', attrs['bean'], node, target_kind='SpringBean')
        elif tag == 'property' and 'ref' in attrs:
            reference(owner, 'CONFIG_BEAN_REFERENCE', attrs['ref'], node, target_kind='SpringBean')
        elif tag == 'import' and 'resource' in attrs:
            reference(owner, 'CONFIG_RESOURCE_REFERENCE', attrs['resource'], node, path=True)
        elif tag in {'component-scan', 'annotation-driven'} and 'base-package' in attrs:
            for value in attrs['base-package'].split(','):
                reference(owner, 'CONFIG_PACKAGE_REFERENCE', value.strip(), node)
        elif root.tag == 'configuration' and tag == 'mapper':
            for key in ('resource', 'class', 'url'):
                if key in attrs:
                    reference(owner, 'MYBATIS_CONFIG_REFERENCE', attrs[key], node, path=key=='resource')
        elif tag == 'typeAlias' and 'type' in attrs:
            owner = declare('MyBatisTypeAlias', attrs.get('alias', attrs['type']), node) or owner
            reference(owner, 'CONFIG_CLASS_REFERENCE', attrs['type'], node)
        elif root.tag == 'tiles-definitions' and tag == 'definition':
            owner = declare('TilesDefinition', attrs.get('name', ''), node) or owner
            if 'extends' in attrs:
                reference(owner, 'VIEW_EXTENDS', attrs['extends'], node, target_kind='TilesDefinition')
            if 'template' in attrs:
                reference(owner, 'VIEW_TEMPLATE', attrs['template'], node, path=True)
        elif root.tag == 'tiles-definitions' and tag == 'put-attribute':
            if attrs.get('value', '').endswith(('.jsp', '.jspf', '.html', '.htm')):
                reference(owner, 'VIEW_TEMPLATE', attrs['value'], node, path=True)
        elif tag == 'intercept-url':
            reference(owner, 'SECURITY_URL_PATTERN', attrs.get('pattern', ''), node, path=True)
            for role in sorted(set(re.findall(r'\bROLE_[A-Z0-9_]+\b', attrs.get('access', '')))):
                reference(owner, 'SECURITY_DECLARED_ROLE', role, node)
        elif root.namespace in {'http://schemas.xmlsoap.org/wsdl/', 'http://www.w3.org/ns/wsdl'}:
            if tag in {'operation', 'portType', 'interface', 'message', 'service', 'binding'} and 'name' in attrs:
                owner = declare('Wsdl' + tag.title(), attrs['name'], node) or owner
            for key in ('message', 'binding', 'type'):
                if key in attrs:
                    reference(owner, 'API_CONTRACT_REFERENCE', attrs[key], node)
        elif root.namespace == 'http://www.w3.org/2001/XMLSchema':
            if tag in {'element', 'complexType', 'simpleType', 'attribute'} and 'name' in attrs:
                owner = declare('Xsd' + tag.title(), attrs['name'], node) or owner
            for key in ('type', 'ref', 'base'):
                if key in attrs:
                    reference(owner, 'API_SCHEMA_REFERENCE', attrs[key], node)
        for child in reversed(node.content):
            if hasattr(child, 'tag'):
                stack.append((child, owner))
    for row, kind, name in pending:
        targets = local.get((kind, name), [])
        if len(targets) == 1:
            row.update(object=targets[0]['id'], resolution='file_static')
        elif len(targets) > 1:
            row['resolution'] = 'ambiguous'
    return counts
