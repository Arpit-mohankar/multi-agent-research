import type { RouteObject } from 'react-router'
import { Layout } from '@/components/layout'
import { Crashed, NothingHere } from '@/components/states'
import { HomePage } from '@/pages/home'
import { PrivacyPage, TermsPage } from '@/pages/legal'
import { QuestionPage } from '@/pages/question'
import { QuestionsPage } from '@/pages/questions'
import { SharedPage } from '@/pages/shared'
import { SignInPage } from '@/pages/sign-in'
import { StepsPage } from '@/pages/steps'

export const routes: RouteObject[] = [
  {
    element: <Layout />,
    errorElement: <Crashed />,
    children: [
      { path: '/', element: <HomePage /> },
      { path: '/sign-in', element: <SignInPage /> },
      { path: '/questions', element: <QuestionsPage /> },
      { path: '/questions/:id', element: <QuestionPage /> },
      { path: '/questions/:id/steps', element: <StepsPage /> },
      { path: '/shared/:id', element: <SharedPage /> },
      { path: '/shared/:id/steps', element: <StepsPage shared /> },
      { path: '/privacy', element: <PrivacyPage /> },
      { path: '/terms', element: <TermsPage /> },
      { path: '*', element: <NothingHere /> },
    ],
  },
]
