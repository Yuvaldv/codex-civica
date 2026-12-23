import type {SidebarsConfig} from '@docusaurus/plugin-content-docs';

const sidebars: SidebarsConfig = {
  lawsSidebar: [
    // The whole menu, with the link to the index page. Rendered by theme/DocSidebarItem/Html from one shared file.
    {type: 'html', value: '<!-- law list -->', customProps: {lawList: true}},
  ],
};

export default sidebars;
