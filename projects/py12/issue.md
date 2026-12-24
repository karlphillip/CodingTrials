# Transactional dependency edits

Deleting or replacing imports leaves stale build dependencies. deps[i] lists the
direct dependencies of module i and is initially acyclic. A transaction is a list
of [module, new_deps] replacements applied in order. The last replacement for a
module wins. All IDs are valid. Duplicate edges and list order have no meaning.
Reject the ENTIRE transaction with [-2] if the final graph has a cycle, including
a self edge. Temporary cycles within a transaction are fine. Otherwise commit and
return the sorted IDs of modules whose direct set changed plus all modules
transitively depending on those modules in the committed graph. A no-op returns [].
The consumer puts -1 after each transaction, even a rejected one. Up to 200 modules.
