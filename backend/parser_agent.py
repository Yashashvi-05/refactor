import os
from pydantic import BaseModel
from typing import List, Dict, Any

from tree_sitter import Language, Parser

try:
    import tree_sitter_python as tspython
    PY_LANGUAGE = Language(tspython.language())
except ImportError:
    PY_LANGUAGE = None

try:
    import tree_sitter_javascript as tsjavascript
    JS_LANGUAGE = Language(tsjavascript.language())
except ImportError:
    JS_LANGUAGE = None

try:
    import tree_sitter_typescript as tstypescript
    TS_LANGUAGE = Language(tstypescript.language_typescript())
except ImportError:
    TS_LANGUAGE = None

try:
    import tree_sitter_go as tsgo
    GO_LANGUAGE = Language(tsgo.language())
except ImportError:
    GO_LANGUAGE = None

class FileStructure(BaseModel):
    filepath: str
    classes: List[str]
    functions: List[str]
    imports: List[Dict[str, Any]]
    exports: List[Dict[str, Any]] = []
    syntax_errors: int = 0

class ParsedStructure(BaseModel):
    files: List[FileStructure]
    dependency_graph: Dict[str, List[Any]]

class ParserAgent:
    def _get_language(self, filepath: str):
        ext = os.path.splitext(filepath)[1].lower()
        if ext == ".py":
            return PY_LANGUAGE, "python"
        elif ext in [".js", ".jsx"]:
            return JS_LANGUAGE, "javascript"
        elif ext in [".ts", ".tsx"]:
            return TS_LANGUAGE, "typescript"
        elif ext == ".go":
            return GO_LANGUAGE, "go"
        return None, None

    def _extract_python(self, root_node, source_bytes) -> tuple:
        classes = []
        functions = []
        imports = []
        exports = []
        
        def traverse(node):
            if node.type == 'class_definition':
                name_node = node.child_by_field_name('name')
                if name_node:
                    name = source_bytes[name_node.start_byte:name_node.end_byte].decode('utf8')
                    classes.append(name)
                    if getattr(node.parent, 'type', None) == 'module' and not name.startswith('_'):
                        exports.append({"name": name, "line": name_node.start_point[0] + 1, "snippet": source_bytes[node.start_byte:node.end_byte].decode('utf8')})
            elif node.type == 'function_definition':
                name_node = node.child_by_field_name('name')
                if name_node:
                    name = source_bytes[name_node.start_byte:name_node.end_byte].decode('utf8')
                    functions.append(name)
                    if getattr(node.parent, 'type', None) == 'module' and not name.startswith('_'):
                        exports.append({"name": name, "line": name_node.start_point[0] + 1, "snippet": source_bytes[node.start_byte:node.end_byte].decode('utf8')})
            elif node.type in ['import_statement', 'import_from_statement']:
                imports.append({
                    "statement": source_bytes[node.start_byte:node.end_byte].decode('utf8').strip(),
                    "line": node.start_point[0] + 1
                })
            
            for child in node.children:
                traverse(child)

        traverse(root_node)
        return classes, functions, imports, exports

    def _extract_js_ts(self, root_node, source_bytes) -> tuple:
        classes = []
        functions = []
        imports = []
        exports = []
        
        def traverse(node):
            if node.type == 'class_declaration':
                name_node = node.child_by_field_name('name')
                if name_node:
                    name = source_bytes[name_node.start_byte:name_node.end_byte].decode('utf8')
                    classes.append(name)
                    if getattr(node.parent, 'type', None) == 'export_statement':
                        exports.append({"name": name, "line": name_node.start_point[0] + 1, "snippet": source_bytes[node.parent.start_byte:node.parent.end_byte].decode('utf8')})
            elif node.type in ['function_declaration', 'method_definition']:
                name_node = node.child_by_field_name('name')
                if name_node:
                    name = source_bytes[name_node.start_byte:name_node.end_byte].decode('utf8')
                    functions.append(name)
                    if getattr(node.parent, 'type', None) == 'export_statement':
                        exports.append({"name": name, "line": name_node.start_point[0] + 1, "snippet": source_bytes[node.parent.start_byte:node.parent.end_byte].decode('utf8')})
            elif node.type == 'lexical_declaration' and getattr(node.parent, 'type', None) == 'export_statement':
                for child in node.children:
                    if child.type == 'variable_declarator':
                        name_node = child.child_by_field_name('name')
                        if name_node:
                            name = source_bytes[name_node.start_byte:name_node.end_byte].decode('utf8')
                            exports.append({"name": name, "line": name_node.start_point[0] + 1, "snippet": source_bytes[node.parent.start_byte:node.parent.end_byte].decode('utf8')})
            elif node.type == 'import_statement':
                imports.append({
                    "statement": source_bytes[node.start_byte:node.end_byte].decode('utf8').strip(),
                    "line": node.start_point[0] + 1
                })
            
            for child in node.children:
                traverse(child)
                
        traverse(root_node)
        return classes, functions, imports, exports

    def _extract_go(self, root_node, source_bytes) -> tuple:
        classes = []
        functions = []
        imports = []
        exports = []
        
        def traverse(node):
            if node.type in ['function_declaration', 'method_declaration']:
                name_node = node.child_by_field_name('name')
                if name_node:
                    name = source_bytes[name_node.start_byte:name_node.end_byte].decode('utf8')
                    functions.append(name)
                    if name and name[0].isupper():
                        exports.append({"name": name, "line": name_node.start_point[0] + 1, "snippet": source_bytes[node.start_byte:node.end_byte].decode('utf8')})
            elif node.type == 'type_spec':
                name_node = node.child_by_field_name('name')
                if name_node:
                    name = source_bytes[name_node.start_byte:name_node.end_byte].decode('utf8')
                    classes.append(name)
                    if name and name[0].isupper():
                        exports.append({"name": name, "line": name_node.start_point[0] + 1, "snippet": source_bytes[node.start_byte:node.end_byte].decode('utf8')})
            elif node.type == 'import_spec':
                path_node = node.child_by_field_name('path')
                if path_node:
                    imports.append({
                        "statement": source_bytes[path_node.start_byte:path_node.end_byte].decode('utf8').strip(),
                        "line": node.start_point[0] + 1
                    })
            
            for child in node.children:
                traverse(child)
                
        traverse(root_node)
        return classes, functions, imports, exports

    def parse_file(self, filepath: str) -> FileStructure:
        lang, lang_name = self._get_language(filepath)
        if not lang:
            return None
            
        parser = Parser(lang)
        
        with open(filepath, 'rb') as f:
            source_bytes = f.read()
            
        tree = parser.parse(source_bytes)
        
        if lang_name == "python":
            classes, functions, imports, exports = self._extract_python(tree.root_node, source_bytes)
        elif lang_name == "go":
            classes, functions, imports, exports = self._extract_go(tree.root_node, source_bytes)
        else:
            classes, functions, imports, exports = self._extract_js_ts(tree.root_node, source_bytes)
            
        syntax_errors = 0
        queue = [tree.root_node]
        while queue:
            node = queue.pop(0)
            if node.type == 'ERROR' or node.is_missing:
                syntax_errors += 1
            queue.extend(node.children)
            
        return FileStructure(
            filepath=filepath,
            classes=classes,
            functions=functions,
            imports=imports,
            exports=exports,
            syntax_errors=syntax_errors
        )

    def parse_string(self, content: str, filepath: str) -> int:
        """Parses an in-memory string and returns the number of AST syntax errors."""
        lang, lang_name = self._get_language(filepath)
        if not lang:
            return 0
            
        parser = Parser(lang)
        source_bytes = content.encode('utf8')
        tree = parser.parse(source_bytes)
        
        syntax_errors = 0
        queue = [tree.root_node]
        while queue:
            node = queue.pop(0)
            if node.type == 'ERROR' or getattr(node, 'is_missing', False):
                syntax_errors += 1
            queue.extend(node.children)
            
        return syntax_errors

    def parse_snippet_to_structure(self, content: str, language: str) -> ParsedStructure:
        ext = ".js"
        if language:
            l = language.lower()
            if l == "python": ext = ".py"
            elif l in ["javascript", "js", "ts", "typescript"]: ext = ".ts"
            elif l == "go": ext = ".go"
        
        filepath = f"snippet{ext}"
        lang, lang_name = self._get_language(filepath)
        
        classes = []
        functions = []
        imports = []
        exports = []
        syntax_errors = 0
        
        if lang:
            try:
                parser = Parser(lang)
                source_bytes = content.encode('utf8')
                tree = parser.parse(source_bytes)
                
                if lang_name == "python":
                    classes, functions, imports, exports = self._extract_python(tree.root_node, source_bytes)
                elif lang_name == "go":
                    classes, functions, imports, exports = self._extract_go(tree.root_node, source_bytes)
                else:
                    classes, functions, imports, exports = self._extract_js_ts(tree.root_node, source_bytes)
                    
                queue = [tree.root_node]
                while queue:
                    node = queue.pop(0)
                    if node.type == 'ERROR' or getattr(node, 'is_missing', False):
                        syntax_errors += 1
                    queue.extend(node.children)
            except Exception as e:
                print(f"Snippet parse error: {e}")
                
        file_struct = FileStructure(
            filepath=filepath,
            classes=classes,
            functions=functions,
            imports=imports,
            exports=exports,
            syntax_errors=syntax_errors
        )
        return ParsedStructure(
            files=[file_struct],
            dependency_graph={filepath: imports}
        )

    def analyze_directory(self, root_dir: str) -> ParsedStructure:
        # Handling exclusions (MVP feature)
        ignore_dirs = {'.git', 'node_modules', 'venv', 'env', '__pycache__', 'dist', 'build', 'vendor'}
        
        structures = []
        for root, dirs, files in os.walk(root_dir):
            dirs[:] = [d for d in dirs if d not in ignore_dirs]
            for file in files:
                if file.endswith(('.py', '.js', '.jsx', '.ts', '.tsx', '.go')):
                    full_path = os.path.join(root, file)
                    try:
                        file_struct = self.parse_file(full_path)
                        if file_struct:
                            structures.append(file_struct)
                    except Exception as e:
                        print(f"Error parsing file {full_path}: {e}")
                        
        dependency_graph = { s.filepath: s.imports for s in structures }
        
        return ParsedStructure(
            files=structures,
            dependency_graph=dependency_graph
        )
