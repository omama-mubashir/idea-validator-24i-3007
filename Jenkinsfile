pipeline {
    agent any

    parameters {
        booleanParam(name: 'RUN_EVAL', defaultValue: false, description: 'Trigger M13 Eval Gate manually (also runs via nightly TimerTrigger)')
    }

    triggers {
        pollSCM('H/2 * * * *')
        cron('H 2 * * *')
    }

    environment {
        TAG = "${env.GIT_COMMIT.take(7)}"
        NAMESPACE = "idea-validator"
        REGISTRY = "localhost:5000/idea-validator"
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
            }
        }

        stage('Build') {
            steps {
                sh '''
                  for svc in gateway ui profile orchestrator tools scouts kb analyst ideation validators scorer verdict critic agentops; do
                    docker build --network=host -t ${REGISTRY}/${svc}:${TAG} -f services/${svc}/Dockerfile .
                  done
                '''
            }
        }

        stage('Push') {
            steps {
                sh './scripts/push_images.sh ${TAG} ${REGISTRY}'
            }
        }

        stage('Deploy') {
            steps {
                withKubeConfig([credentialsId: 'k8s-kubeconfig']) {
                    sh '''
                      kubectl apply -f k8s/
                      for svc in gateway ui profile orchestrator tools scouts kb analyst ideation validators scorer verdict critic agentops; do
                        kubectl set image deployment/${svc} ${svc}=${REGISTRY}/${svc}:${TAG} -n ${NAMESPACE} || true
                      done
                      kubectl rollout status deployment/gateway -n ${NAMESPACE} --timeout=120s
                    '''
                }
            }
        }

        stage('Smoke') {
            steps {
                withKubeConfig([credentialsId: 'k8s-kubeconfig']) {
                    sh './scripts/smoke_test.sh ${NAMESPACE}'
                }
            }
        }

        stage('Eval') {
            when {
                anyOf {
                    triggeredBy 'TimerTrigger'
                    expression { return params.RUN_EVAL == true }
                }
            }
            steps {
                withKubeConfig([credentialsId: 'k8s-kubeconfig']) {
                    sh '''
                      kubectl delete job evaluation-job -n ${NAMESPACE} --ignore-not-found
                      kubectl apply -f k8s/06-cronjobs-jobs.yaml
                      kubectl wait --for=condition=complete job/evaluation-job -n ${NAMESPACE} --timeout=180s
                      ./scripts/check_eval.sh ${NAMESPACE}
                    '''
                }
            }
        }
    }

    post {
        failure {
            echo 'Pipeline failed, nothing promoted. Rolling back deployment/gateway in idea-validator...'
            withKubeConfig([credentialsId: 'k8s-kubeconfig']) {
                sh 'kubectl rollout undo deployment/gateway -n ${NAMESPACE} || true'
            }
        }
    }
}
