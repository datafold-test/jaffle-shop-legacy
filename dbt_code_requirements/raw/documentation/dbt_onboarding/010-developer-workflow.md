| Previous chapter | Next chapter |
|:---|---:|
| [Getting started with dbt](000-start-here.md) | [Clean code principles for dbt projects](020-clean-code-principles-for-dbt-projects.md) |

**Table of contents**

- [Glossary](#glossary)
- [Overview of dbt integrations](#overview-of-dbt-integrations)
- [Overview of CI/CD process](#overview-of-ci%2Fcd-process)
- [Overview of developer workflow](#overview-of-developer-workflow)
- [Step 1: Create a feature branch](#step-1%3A-create-a-feature-branch)
  - [If you forgot to create a branch before developing](#if-you-forgot-to-create-a-branch-before-developing)
- [Step 2: Commit to your feature branch frequently](#step-2%3A-commit-to-your-feature-branch-frequently)
- [Step 3: Keep your feature branch up to date](#step-3%3A-keep-your-feature-branch-up-to-date)
- [Step 4: Resolve any conflicts as soon as they arise to keep development smooth](#step-4%3A-resolve-any-conflicts-as-soon-as-they-arise-to-keep-development-smooth)
- [Step 5: Move your development to higher environment](#step-5%3A-move-your-development-to-higher-environment)

---

# Glossary

- **ADO (Azure DevOps):** Ecolab’s Git platform used for remote repositories, pull requests, and validation pipelines.
- **Branch:** A separate line of development in Git. This workflow uses `feature`, `dev`, and `main` branches.
- **CI/CD:** Continuous Integration and Continuous Delivery process that validates and promotes code changes between environments.
- **Commit and sync:** dbt Studio action that commits local changes and pushes them to the remote branch.
- **dbt Cloud environments:** The runtime environments (`development`, `staging`, `production`) where dbt jobs and models are executed.
- **dbt Studio:** The dbt Cloud IDE where you develop models, manage branches, and run Git actions.
- **Feature branch:** A branch created from `dev` for isolated development work before promotion.
- **Merge conflict:** A conflict created when Git cannot automatically combine changes from different branches.
- **PR (Pull Request):** A request to merge changes from one branch into another (for example, `feature/*` into `dev`).
- **Pull from remote:** Action that updates your local feature branch with newer commits from its remote counterpart.
- **Pull from "dev":** Action that updates your feature branch with the latest commits from the remote `dev` branch.
- **Schema:** A logical grouping of database objects in Snowflake (for example, `core`, `publish`, or private developer schemas).


# Overview of dbt integrations

The developer workflow integrates three key components:

- **dbt Cloud environments**: `development`, `staging`, and `production` for model development and deployment
- **Azure DevOps branches**: `feature` branches for isolated work, `dev` branch for integration, and `main` branch for production
- **Snowflake databases/schemas**: corresponding environments for testing and running dbt models
    - `dev` database with private, developer-specific schemas (e.g., `dbt_tkaczmarek`) for development and testing, plus `core` and `publish` schemas for integration and pre-production testing
    - `prd` database with `core` and `publish` schemas for production models and data sharing

> **Note:** The `core` and `publish` schemas are preconfigured, but you can add more schemas by editing the `dbt_project.yml` file if your project requires additional data separation.

The diagram below shows how these components work together:

![dbt architecture](assets/diagrams/dbt_Cloud_architecture_environments_git_branches_folders_db_schemas.png)


# Overview of CI/CD process

Please find below the overview of the CI/CD process.

![ci_cd process](assets/diagrams/ci_cd_process.png)


# Overview of developer workflow

1. Clone the repository you want to work on. dbt Studio does this automatically.
2. Create a `feature` branch from the `dev` branch for your work.
3. Commit and sync your changes frequently to both your local and remote `feature` branch.
    - Stay in your `feature` branch until your development and testing are complete and release-ready.
    - Regularly rebase or merge updates from the remote version of your feature branch to stay in sync with teammates (pull from remote).
    - Frequently rebase or merge changes from `dev` to keep your branch up to date (pull from "dev").

![development workflow](assets/screenshots/development_workflow.png)


# Step 1: Create a feature branch

Before starting any work on your project, create a new feature branch from the `dev` branch. This ensures your changes are isolated and easy to manage.

1. Click the **Create branch** button and enter a name for your feature branch.

    ![create branch](assets/screenshots/create_branch.png)

    ![create branch submit](assets/screenshots/create_branch_submit.png)

2. Once created, you will automatically switch to this new branch.

    ![current branch](assets/screenshots/current_branch.png)

3. You are now ready to begin working with dbt and building your models.

## If you forgot to create a branch before developing

If you started making changes without creating a feature branch, you can still save your work to a new branch.

1. Click the **Commit to new branch** button. Enter a name for your new feature branch and provide a commit message.

    ![commit to new branch](assets/screenshots/commit_to_new_branch.png)
    
    ![commit to new branch details](assets/screenshots/commit_to_new_branch_details.png)

2. This action will create a new branch, commit your changes to your local dbt Studio branch, and push the branch to the remote repository in Azure DevOps (ADO).


# Step 2: Commit to your feature branch frequently

Frequent commits help you track your progress, make it easier to revert changes if needed, and improve collaboration by sharing smaller, manageable updates with your team.

1. Click the **Commit and sync** button to commit your changes to your local dbt Studio branch, and push the branch to the remote repository in Azure DevOps (ADO).

    ![commit and sync](assets/screenshots/commit_and_sync.png)

    ![commit and sync details](assets/screenshots/commit_and_sync_details.png)


# Step 3: Keep your feature branch up to date

If multiple developers are working on the same feature branch, make sure to frequently pull the remote version of the branch. This keeps everyone’s work in sync and reduces the risk of overwriting each other's changes.

1. If you see the **Pull from remote** button, click it. This indicates that someone else has updated the remote version of your current branch. Pulling ensures your local branch stays in sync.

    ![pull from remote](assets/screenshots/pull_from_remote.png)

2. dbt Studio automatically checks for new changes on the remote version of the branch. For example after you click the **Commit and sync** button (see Step 2), or when you browse your project files with no uncommitted changes.


It is also important to regularly update your feature branch with the latest changes from the `dev` branch. This helps prevent merge conflicts and ensures your work is compatible with the most recent updates from other team members.

1. If you see the **Pull from "dev"** button, click it. This means the remote `dev` branch has been updated by someone else. Pulling these changes will keep your feature branch up to date with the latest updates from `dev`.

    ![pull from dev](assets/screenshots/pull_from_dev.png)

2. dbt Studio automatically checks for new changes in the `dev` branch. For example after you click the **Commit and sync** button (see Step 2), or when you browse your project files with no uncommitted changes.


# Step 4: Resolve any conflicts as soon as they arise to keep development smooth

Merge conflicts often occur when multiple users are simultaneously making edits to the same section in the same file. This makes it difficult for `git` to decide what changes to incorporate in the final merge. The merge conflict process provides you the ability to choose which lines of code you'd like to preserve and commit.

1. When a merge conflict occurs, the **Commit and resolve** button will appear. The affected file and conflicting lines will be highlighted with conflict markers (`<<<<<<<`, `=======`, `>>>>>>>`).

    ![merge conflict](assets/screenshots/merge_conflict.png)

2. To resolve merge conflict choose which lines of code you'd like to preserve, and delete the rest. Delete also the special flags or conflict markers that highlight the merge conflict.


# Step 5: Move your development to higher environment

When your code complies with best practices, styling guides, is tested, documented, and production release-ready, move it to a higher dbt environment (dbt development → dbt staging | git feature/xyz → git dev). In staging, you can execute integration and pre-production tests.

> **Important:** Never move unfinished development to staging, as everything there will be promoted to production and cherry-picking is not allowed.

1. Create a pull request (PR) from your feature branch into `dev` using Azure DevOps or dbt Studio.
    - The PR template opens automatically. Use it to document your PR clearly and remove irrelevant sections. Use the checklist at the end of the template as a reminder for important steps.
    - Do not add reviewers or approvers.

    ![create a PR on ADO](assets/screenshots/create_pr_on_ado.png)

2. Automatic validation steps execute, including:
    - Feature branch is up-to-date with the target `dev` branch
    - Project configuration complies with Ecolab standards
    - No lint errors
    - New development and dependent models build successfully
    - Development complies with dbt best practices using `dbt_project_evaluator`
    - Additional experimental AI-based checks

3. If validation errors occur, click the failed step to view Azure DevOps pipeline or dbt CI job logs. Fix errors in your feature branch and commit and sync—this automatically restarts all validation steps. Do not manually trigger dbt CI job or restart steps.

4. When all validations pass, the PR automatically completes.
    - Your feature branch is deleted from remote. Remove it also in your dbt Studio (prune branches).

      ![prune branches](assets/screenshots/prune_branches.png)

      ![this branches will be pruned](assets/screenshots/this_branches_will_be_pruned.png)


5. The dbt merge job executes automatically, building your models and all dependent models in the dbt staging environment.

---

| Previous chapter | Next chapter |
|:---|---:|
| [Getting started with dbt](000-start-here.md) | [Clean code principles for dbt projects](020-clean-code-principles-for-dbt-projects.md) |
