# Semantic Versioning

Given a version number MAJOR.MINOR.PATCH, increment the:

- MAJOR version when you make incompatible changes
- MINOR version when you add functionality in a backward compatible manner
- PATCH version when you make backward compatible bug fixes

## Workflow

1. For any change to a content to this repository please maintain `CHANGELOG.md` file and if required also the `README.md` file.
2. Please assign a new version and document the changes
3. After `commit` and `push` please create a tag with version and assign it to your commit. For example:
    - name: `1.4.0`
    - description: `Version 1.4.0`

## Reasons behind

- To persist history of changes.
- This repo should be a part of every dbt Cloud project (imported as package) and must be referenced with version number (git tag name) in file `packages.yml`.
