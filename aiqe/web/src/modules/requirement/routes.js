export default {
  name: 'requirement',
  menu: [
    { id: 'requirements', name: 'Requirements', title: '需求列表', icon: 'Tickets', path: '/requirements' },
    { id: 'requirement-review', name: 'RequirementReview', title: '需求评审', icon: 'DocumentChecked', path: '/requirement-review' },
  ],
  routes: [
    { name: 'RequirementReview', path: '/requirement-review', component: () => import('./views/Review.vue'), meta: { title: '需求评审' } },
    { name: 'Requirements', path: '/requirements', component: () => import('./views/Requirements.vue'), meta: { title: '需求列表' } },
  ]
}
